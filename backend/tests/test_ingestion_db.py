"""Real PostgreSQL tests: set ERRATA_TEST_DATABASE_URL to a disposable migrated DB."""
import os
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from errata.api.app import create_app
from errata.settings import Settings
from test_ingestion import pdf_bytes


def metadata(**changes):
    value = dict(manufacturer='Synthetic', family_name='Fixture', publisher_document_id=str(uuid4()),
                 title='Synthetic fixture', kind='datasheet', revision_label='A',
                 source_url='https://example.org/fixture', terms_url='https://example.org/terms',
                 rights_status='approved_local', review_by='Test fixture author',
                 permitted_uses='local testing', retrieved_at='2026-11-30T00:00:00Z')
    value.update(changes)
    return value


@pytest.fixture
def configured(tmp_path):
    url = os.environ.get('ERRATA_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires isolated real PostgreSQL; see INGESTION_BACKEND.md')
    return Settings(database_url=url, artifact_root=tmp_path, lease_seconds=3)


def upload(client, meta, data=None, key=None):
    return client.post('/v1/documents', data={'metadata': json.dumps(meta)},
                       files={'file': ('fixture.pdf', data or pdf_bytes(), 'application/pdf')},
                       headers={'Idempotency-Key': key or str(uuid4())})


def test_upload_replay_conflict_versions_and_evidence(configured):
    from errata.worker import run_once
    with TestClient(create_app(configured)) as client:
        meta, key = metadata(), str(uuid4())
        first = upload(client, meta, key=key)
        assert first.status_code == 202, first.text
        first = first.json()
        assert upload(client, meta, key=key).json() == first
        assert upload(client, meta).status_code == 200
        assert upload(client, dict(meta, title='changed'), key=key).status_code == 409
        second = upload(client, dict(meta, revision_label='B'), pdf_bytes(90)).json()
        assert second['document_id'] == first['document_id']
        assert second['version_id'] != first['version_id']
        assert len(client.get(f"/v1/documents/{first['document_id']}/versions").json()['items']) == 2
        assert client.get(f"/v1/versions/{first['version_id']}/pages/1").status_code == 404
        assert run_once(configured)
        assert run_once(configured)
        page = client.get(f"/v1/versions/{second['version_id']}/pages/1")
        assert page.status_code == 200, page.text
        assert page.json()['width_pt'] == 200
        assert client.get(page.json()['image_url']).headers['content-type'] == 'image/png'
        assert client.get(f"/v1/jobs/{second['job_id']}").json()['status'] == 'needs_review'
        assert client.get('/v1/jobs/not-a-uuid').status_code == 422
        assert client.get('/v1/documents?limit=0').status_code == 422
        assert client.get('/v1/documents?cursor=bad').status_code == 422


def test_lease_fencing_and_bounded_attempts(configured):
    from errata.jobs import claim, heartbeat, fail
    from errata.db import connect
    with TestClient(create_app(configured)) as client:
        created = upload(client, metadata()).json()
    job = claim(configured)
    assert job and str(job['id']) == created['job_id']
    with connect(configured) as conn:
        conn.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s", (job['id'],))
    successor = claim(configured)
    assert successor['lease_token'] != job['lease_token']
    assert not heartbeat(configured, job)
    assert heartbeat(configured, successor)
    assert not fail(configured, job, True)
    assert fail(configured, successor, True)
    with TestClient(create_app(configured)) as client:
        assert client.post(f"/v1/jobs/{created['job_id']}/retry").status_code == 202
    last = claim(configured)
    assert fail(configured, last, True)
    with TestClient(create_app(configured)) as client:
        assert client.post(f"/v1/jobs/{created['job_id']}/retry").status_code == 409


def test_concurrent_uploads_share_one_revision_and_two_worker_slots(configured):
    from concurrent.futures import ThreadPoolExecutor
    from errata.jobs import claim, fail
    with TestClient(create_app(configured)) as client:
        meta = metadata()
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(lambda _: upload(client,meta), range(4)))
        assert all(r.status_code in (200,202,503) for r in responses)
        assert all(r.json()['error']['retryable'] for r in responses if r.status_code==503)
        # Busy requests are rejected before reading bytes; retry them once the
        # two accepted validations have exited, preserving content identity.
        responses = [upload(client,meta) if r.status_code==503 else r for r in responses]
        assert sorted(r.status_code for r in responses) == [200,200,200,202]
        assert len({r.json()['version_id'] for r in responses}) == 1
        upload(client,metadata())
        upload(client,metadata())
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = list(pool.map(lambda _: claim(configured), range(3)))
    assert sum(j is not None for j in jobs) == 2
    for job in jobs:
        if job:
            fail(configured,job,False)
    final = claim(configured)
    assert final
    fail(configured,final,False)


def test_stale_publication_cannot_create_pages_and_database_blocks_mutation(configured, tmp_path):
    from errata.jobs import claim, fail
    from errata.worker import publish
    from errata.pdf import parse_pdf
    from errata.db import connect
    import psycopg
    with TestClient(create_app(configured)) as client:
        created = upload(client,metadata()).json()
    old = claim(configured)
    with connect(configured) as conn:
        conn.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s",(old['id'],))
    successor = claim(configured)
    source = tmp_path / 'source.pdf'
    source.write_bytes(pdf_bytes())
    output = tmp_path / 'render'
    manifest = parse_pdf(source,output,render=True)
    assert not publish(configured,old,manifest,output)
    with connect(configured) as conn:
        assert conn.execute('SELECT count(*) AS n FROM pages WHERE version_id=%s',(old['version_id'],)).fetchone()['n'] == 0
    assert publish(configured,successor,manifest,output)
    with pytest.raises(psycopg.Error, match='immutable'):
        with connect(configured) as conn:
            conn.execute("UPDATE document_versions SET revision_label='rewritten' WHERE id=%s", (old['version_id'],))


def test_real_worker_process_death_recovers_once(configured):
    import subprocess
    import sys
    import time
    import signal
    from errata.db import connect
    from errata.worker import run_once
    from pypdf import PdfWriter, PdfReader
    from test_ingestion import text_pdf
    import io
    writer = PdfWriter()
    for _ in range(200):
        writer.add_page(PdfReader(io.BytesIO(text_pdf(90))).pages[0])
    data = io.BytesIO()
    writer.write(data)
    with TestClient(create_app(configured)) as client:
        created = upload(client,metadata(),data.getvalue()).json()
    environment = dict(os.environ, ERRATA_DATABASE_URL=configured.database_url.get_secret_value(),
                       ERRATA_ARTIFACT_ROOT=str(configured.artifact_root),ERRATA_LEASE_SECONDS='3')
    worker = subprocess.Popen([sys.executable,'-m','errata.worker','--once'], env=environment,
                              start_new_session=True)
    try:
        deadline = time.monotonic()+10
        while time.monotonic()<deadline:
            with connect(configured) as conn:
                row = conn.execute('SELECT status FROM jobs WHERE id=%s',(created['job_id'],)).fetchone()
            if row['status']=='running':
                break
            time.sleep(.01)
        else:
            pytest.fail('worker did not claim real job')
        os.killpg(worker.pid,signal.SIGKILL)
        worker.wait(timeout=5)
        time.sleep(3.1)
        assert run_once(configured)
        with connect(configured) as conn:
            assert conn.execute('SELECT count(*) AS n FROM pages WHERE version_id=%s',(created['version_id'],)).fetchone()['n']==200
            job = conn.execute('SELECT * FROM jobs WHERE id=%s',(created['job_id'],)).fetchone()
            assert job['attempts']==2 and job['status']=='needs_review'
            assert conn.execute('SELECT count(*) AS n FROM extraction_runs WHERE version_id=%s',(created['version_id'],)).fetchone()['n']==1
    finally:
        if worker.poll() is None:
            os.killpg(worker.pid,signal.SIGKILL)
            worker.wait()


def test_stable_pagination_and_region_lookup(configured):
    from errata.worker import run_once
    from test_ingestion import text_pdf
    with TestClient(create_app(configured)) as client:
        created=upload(client,metadata(),text_pdf()).json()
        assert run_once(configured)
        seen=[]
        cursor=None
        while True:
            result=client.get('/v1/documents',params={'limit':2,**({'cursor':cursor} if cursor else {})}).json()
            seen.extend(r['document_id'] for r in result['items'])
            cursor=result['next_cursor']
            if cursor is None:
                break
        assert len(seen)==len(set(seen)) and created['document_id'] in seen
        page=client.get(f"/v1/versions/{created['version_id']}/pages/1").json()
        region=client.get('/v1/regions/'+page['regions'][0]['region_id']).json()
        assert region['version_id']==created['version_id']
        assert region['bbox']==page['regions'][0]['bbox']
        assert client.get('/v1/regions/'+str(uuid4())).status_code==404
