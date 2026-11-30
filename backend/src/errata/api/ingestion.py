import asyncio
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, Header, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator
import psycopg
from psycopg.types.json import Jsonb
from redis import Redis
from starlette.exceptions import HTTPException

from errata.artifacts import ArtifactStore
from errata.db import connect
from errata.capacity import Capacity
from errata.pdf import InvalidPDF, parse_pdf

MAX_UPLOAD = 25_000_000
# Admission is process-shared and precedes submission, so this executor has no
# unbounded queue of upload bodies. Future callbacks run on actual thread exit.
INGEST_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix='errata-upload')


class APIError(Exception):
    def __init__(self, status, code, message, retryable=False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


def error_response(status, code, message, retryable=False):
    return JSONResponse(status_code=status, content={'error': {'code': code, 'message': message,
        'retryable': retryable, 'request_id': str(uuid4()), 'details': {}}})


class UploadLimit:
    """Bound the ASGI stream before Starlette multipart spooling, even chunked."""
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'] != '/v1/documents' or scope['method'] != 'POST':
            return await self.app(scope, receive, send)
        try:
            slot = Capacity(self.settings.artifact_root).acquire()
        except OSError:
            return await error_response(503, 'storage_unavailable', 'Admission storage is unavailable', True)(scope, receive, send)
        if slot is None:
            return await error_response(503, 'ingestion_busy', 'Ingestion capacity is busy; retry later', True)(scope, receive, send)
        cancelled = threading.Event()
        state = scope.setdefault('state', {})
        state['ingestion_cancelled'] = cancelled
        size = 0
        watcher = None
        async def watch_disconnect():
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    cancelled.set()
                    return
        async def bounded():
            nonlocal size, watcher
            message = await receive()
            if message['type'] == 'http.disconnect':
                cancelled.set()
            size += len(message.get('body', b''))
            if size > MAX_UPLOAD + 65_536:
                raise HTTPException(413, 'Upload exceeds the size limit')
            if message['type'] == 'http.request' and not message.get('more_body', False):
                watcher = asyncio.create_task(watch_disconnect())
            return message
        try:
            # Slow/incomplete bodies cannot reserve capacity forever.
            async with asyncio.timeout(30):
                await self.app(scope, bounded, send)
        except TimeoutError:
            await error_response(503, 'upload_timeout', 'Upload deadline exceeded; retry later', True)(scope, receive, send)
        finally:
            cancelled.set()
            future = state.get('ingestion_future')
            if future is None:
                slot.release()
            else:
                future.add_done_callback(lambda _: slot.release())
            if watcher:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)


Text = Annotated[str, Field(min_length=1, max_length=500)]


class Metadata(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    manufacturer: Text
    family_name: Text
    publisher_document_id: Text
    title: Text
    kind: Literal['datasheet', 'manual', 'erratum']
    revision_label: Text
    source_url: HttpUrl
    terms_url: HttpUrl
    rights_status: Literal['approved_local']
    review_by: Text
    permitted_uses: Text
    retrieved_at: datetime
    published_at: date | None = None

    @field_validator('retrieved_at')
    @classmethod
    def utc(cls, value):
        if value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
            raise ValueError('UTC required')
        return value

    @field_validator('source_url', 'terms_url')
    @classmethod
    def bounded_url(cls, value):
        if len(str(value)) > 2048 or value.username or value.password:
            raise ValueError('invalid provenance URL')
        return value


def envelope(row):
    return {key: str(row[key]) for key in ('document_id', 'version_id', 'job_id', 'status')}


def job_envelope(row):
    return dict(job_id=str(row['id']), version_id=str(row['version_id']), status=row['status'],
                stage=row['stage'], progress=row['progress'], safe_error=row['safe_error'],
                retryable=row['retryable'])


def install(app, settings):
    router = APIRouter(prefix='/v1')
    app.add_middleware(UploadLimit, settings=settings)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error_response(exc.status_code, 'upload_too_large' if exc.status_code == 413 else 'invalid_request',
                              'Upload exceeds the size limit' if exc.status_code == 413 else 'Request could not be processed')

    @app.exception_handler(APIError)
    async def api_error(request, exc):
        return error_response(exc.status, exc.code, exc.message, exc.retryable)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error_response(422, 'invalid_request', 'Request parameters are invalid')

    @app.exception_handler(psycopg.Error)
    async def db_error(request, exc):
        return error_response(503, 'service_unavailable', 'Database is temporarily unavailable', True)

    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        return error_response(503, 'storage_unavailable', 'Artifact storage is unavailable', True)

    @router.post('/documents')
    async def upload(request: Request, file: UploadFile = File(), metadata: str = Form(max_length=16000),
                     idempotency_key: UUID = Header()):
        try:
            meta = Metadata.model_validate_json(metadata).model_dump(mode='json')
        except ValidationError:
            raise APIError(422, 'invalid_metadata', 'Complete valid provenance and explicit local rights approval are required')
        if file.content_type != 'application/pdf':
            raise APIError(415, 'invalid_pdf', 'A PDF file is required')
        data = bytearray()
        while block := await file.read(65536):
            data.extend(block)
            if len(data) > MAX_UPLOAD:
                raise APIError(413, 'upload_too_large', 'PDF exceeds 25,000,000 bytes')
        if not data.startswith(b'%PDF-'):
            raise APIError(415, 'invalid_pdf', 'A valid PDF is required')
        def ingest():
            with tempfile.TemporaryDirectory() as temporary:
                source = Path(temporary) / 'source.pdf'
                source.write_bytes(data)
                try:
                    parsed = parse_pdf(source, Path(temporary) / 'parsed', timeout=settings.parser_timeout_seconds,
                                       cancelled=request.state.ingestion_cancelled)
                except InvalidPDF as exc:
                    raise APIError(415, 'invalid_pdf', str(exc)) from None
            store = ArtifactStore(settings.artifact_root)
            digest = hashlib.sha256(data).hexdigest()
            fingerprint = hashlib.sha256((digest + json.dumps(meta, sort_keys=True)).encode()).hexdigest()
            with connect(settings, cancelled=request.state.ingestion_cancelled) as conn:
                # Short global transaction serializes duplicate/key decisions, not parsing.
                conn.execute('SELECT pg_advisory_xact_lock(71321001)')
                prior = conn.execute('SELECT fingerprint,job_id FROM upload_keys WHERE key=%s', (idempotency_key,)).fetchone()
                if prior and prior['fingerprint'] != fingerprint:
                    raise APIError(409, 'idempotency_conflict', 'This upload key was used for different content or metadata')
                if prior:
                    row = conn.execute('SELECT v.document_id,j.version_id,j.id AS job_id,j.status FROM jobs j JOIN document_versions v ON v.id=j.version_id WHERE j.id=%s', (prior['job_id'],)).fetchone()
                    return 200, envelope(row)
                document = conn.execute('SELECT id FROM documents WHERE manufacturer=%s AND family_name=%s AND publisher_document_id=%s',
                    (meta['manufacturer'], meta['family_name'], meta['publisher_document_id'])).fetchone()
                document_id = document['id'] if document else uuid4()
                if not document:
                    conn.execute('INSERT INTO documents VALUES (%s,%s,%s,%s,%s,%s)',
                        (document_id, meta['manufacturer'],meta['family_name'],meta['publisher_document_id'],meta['title'],meta['kind']))
                row = conn.execute('SELECT v.document_id,j.version_id,j.id AS job_id,j.status FROM document_versions v JOIN jobs j ON j.version_id=v.id WHERE v.document_id=%s AND v.sha256=%s', (document_id,digest)).fetchone()
                status = 200
                if not row:
                    key = store.put(bytes(data))
                    version_id, job_id = uuid4(), uuid4()
                    conn.execute('INSERT INTO document_versions(id,document_id,revision_label,sha256,artifact_key,metadata,page_count) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                        (version_id,document_id,meta['revision_label'],digest,key,Jsonb(meta),parsed['page_count']))
                    conn.execute("INSERT INTO jobs(id,version_id,status) VALUES (%s,%s,'queued')", (job_id,version_id))
                    row = dict(document_id=document_id,version_id=version_id,job_id=job_id,status='queued')
                    status = 202
                conn.execute('INSERT INTO upload_keys VALUES (%s,%s,%s)', (idempotency_key,fingerprint,row['job_id']))
            # Durable jobs survive notification failure; worker polls PostgreSQL.
            if settings.queue_url:
                try:
                    with Redis.from_url(settings.queue_url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1) as queue:
                        queue.publish('errata:ingestion', str(row['job_id']))
                except Exception:
                    pass
            return status, envelope(row)
        future = INGEST_EXECUTOR.submit(ingest)
        request.state.ingestion_future = future
        wrapped = asyncio.wrap_future(future)
        wrapped.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        status, result = await asyncio.shield(wrapped)
        return JSONResponse(status_code=status, content=result)

    def versions(conn, document_id):
        rows = conn.execute('SELECT v.id AS version_id,v.revision_label,v.sha256,j.status,j.id AS job_id FROM document_versions v JOIN jobs j ON j.version_id=v.id WHERE document_id=%s ORDER BY v.created_at,v.id', (document_id,)).fetchall()
        return [dict(r,version_id=str(r['version_id']),job_id=str(r['job_id'])) for r in rows]

    @router.get('/documents')
    def documents(limit: int = Query(20, ge=1, le=100), cursor: UUID | None = None):
        with connect(settings) as conn:
            rows = conn.execute('SELECT * FROM documents WHERE (%s::uuid IS NULL OR id>%s) ORDER BY id LIMIT %s', (cursor,cursor,limit+1)).fetchall()
            items = [dict(document_id=str(r['id']), title=r['title'],manufacturer=r['manufacturer'],
                          family_name=r['family_name'],kind=r['kind'],versions=versions(conn,r['id'])) for r in rows[:limit]]
            return dict(items=items,next_cursor=str(rows[limit-1]['id']) if len(rows)>limit else None)

    @router.get('/documents/{document_id}/versions')
    def document_versions(document_id: UUID):
        with connect(settings) as conn:
            if not conn.execute('SELECT id FROM documents WHERE id=%s', (document_id,)).fetchone():
                raise APIError(404,'not_found','Document is unavailable')
            return {'items': versions(conn,document_id)}

    @router.get('/jobs/{job_id}')
    def job(job_id: UUID):
        with connect(settings) as conn:
            row = conn.execute('SELECT * FROM jobs WHERE id=%s', (job_id,)).fetchone()
            if not row:
                raise APIError(404,'not_found','Job is unavailable')
            return job_envelope(row)

    @router.post('/jobs/{job_id}/retry', status_code=202)
    def retry(job_id: UUID, request: Request):
        if request.client and request.client.host not in ('127.0.0.1','::1','testclient'):
            raise APIError(403,'local_only','Retry requires local owner access')
        with connect(settings) as conn:
            row = conn.execute("UPDATE jobs SET status='queued',stage='queued',safe_error=NULL,retryable=false WHERE id=%s AND status='failed' AND retryable AND attempts<3 RETURNING *", (job_id,)).fetchone()
            if not row:
                raise APIError(409,'retry_unavailable','Job cannot be retried')
            return job_envelope(row)

    @router.get('/versions/{version_id}/pages/{page_number}')
    def page(version_id: UUID, page_number: int):
        with connect(settings) as conn:
            row = conn.execute('SELECT p.*,v.page_count FROM pages p JOIN document_versions v ON v.id=p.version_id WHERE version_id=%s AND page_number=%s', (version_id,page_number)).fetchone()
            if not row:
                raise APIError(404,'not_found','Page evidence is unavailable')
            regions = conn.execute('SELECT id AS region_id,kind,bbox,text,review_status FROM regions WHERE page_id=%s ORDER BY id', (row['id'],)).fetchall()
            return dict(version_id=str(version_id),page_number=page_number,page_count=row['page_count'],
                        width_pt=row['width_pt'],height_pt=row['height_pt'],rotation=row['rotation'],
                        image_url=f'/v1/versions/{version_id}/pages/{page_number}/image',
                        regions=[dict(r,region_id=str(r['region_id'])) for r in regions])

    @router.get('/versions/{version_id}/pages/{page_number}/image')
    def image(version_id: UUID, page_number: int):
        with connect(settings) as conn:
            row = conn.execute('SELECT render_key FROM pages WHERE version_id=%s AND page_number=%s', (version_id,page_number)).fetchone()
        if not row:
            raise APIError(404,'not_found','Page image is unavailable')
        try:
            data = ArtifactStore(settings.artifact_root).read(row['render_key'])
        except FileNotFoundError:
            raise APIError(404,'not_found','Page image is unavailable') from None
        return Response(data, media_type='image/png', headers={'X-Content-Type-Options':'nosniff'})

    @router.get('/regions/{region_id}')
    def region(region_id: UUID):
        with connect(settings) as conn:
            row = conn.execute('SELECT r.id AS region_id,p.version_id,p.page_number,r.kind,r.bbox,r.text,r.review_status FROM regions r JOIN pages p ON p.id=r.page_id WHERE r.id=%s', (region_id,)).fetchone()
            if not row:
                raise APIError(404,'not_found','Region is unavailable')
            return dict(row,region_id=str(row['region_id']),version_id=str(row['version_id']))

    app.include_router(router)
