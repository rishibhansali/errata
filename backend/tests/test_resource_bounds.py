import asyncio
import json
import threading
from uuid import uuid4

from errata.api.app import create_app
from errata.settings import Settings
from test_ingestion import pdf_bytes
from test_ingestion_db import metadata


def test_admission_precedes_body_and_survives_cancel_disconnect(tmp_path, monkeypatch):
    import errata.api.ingestion as ingestion
    original = ingestion.parse_pdf
    release = threading.Event()
    entered = []

    def held(*args, **kwargs):
        entered.append(threading.get_ident())
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(ingestion, 'parse_pdf', held)
    app = create_app(Settings(artifact_root=tmp_path))
    boundary = 'fixture-boundary'
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'
            +json.dumps(metadata())+f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="f.pdf"\r\nContent-Type: application/pdf\r\n\r\n').encode()+pdf_bytes()+f'\r\n--{boundary}--\r\n'.encode()

    async def scenario():
        def request():
            reads, messages, disconnect = [], [], asyncio.Event()
            async def receive():
                if not reads:
                    reads.append(True)
                    return {'type':'http.request','body':body,'more_body':False}
                await disconnect.wait()
                return {'type':'http.disconnect'}
            async def send(message):
                messages.append(message)
            scope = dict(type='http',asgi={'version':'3.0'},http_version='1.1',
                         method='POST',scheme='http',path='/v1/documents',raw_path=b'/v1/documents',
                         query_string=b'',root_path='',client=('127.0.0.1',1234),server=('test',80),
                         headers=[(b'content-type',f'multipart/form-data; boundary={boundary}'.encode()),
                                  (b'idempotency-key',str(uuid4()).encode())])
            return asyncio.create_task(app(scope,receive,send)), reads, messages, disconnect
        first, second = request(), request()
        try:
            async with asyncio.timeout(3):
                while len(entered)<2:
                    await asyncio.sleep(.01)
            third = request()
            await asyncio.wait_for(asyncio.shield(third[0]),.3)
            assert not third[1], 'busy upload body must not be read/spooled'
            assert third[2][0]['status']==503
            assert json.loads(third[2][-1]['body'])['error']['retryable']
            assert len(entered)==2
            first[0].cancel()
            second[3].set()  # transport disconnect while parsing
            await asyncio.sleep(.05)
            fourth = request()
            await asyncio.wait_for(asyncio.shield(fourth[0]),.3)
            assert not fourth[1], 'cancelled work must retain its slot until its thread exits'
            release.set()
            await asyncio.gather(first[0],second[0],return_exceptions=True)
            async with asyncio.timeout(3):
                while True:
                    next_request=request()
                    await next_request[0]
                    if next_request[1]:
                        break
                    await asyncio.sleep(.01)
            assert len(entered)==3
        finally:
            release.set()
            await asyncio.gather(first[0],second[0],return_exceptions=True)
    asyncio.run(scenario())


def test_worker_shares_upload_capacity(tmp_path):
    from errata.capacity import Capacity
    from errata.worker import run_once
    settings=Settings(artifact_root=tmp_path)
    first,second=Capacity(tmp_path).acquire(),Capacity(tmp_path).acquire()
    assert first and second
    try:
        assert run_once(settings) is False  # no DB access while all slots are occupied
    finally:
        first.release()
        second.release()


def test_capacity_is_shared_across_processes(tmp_path):
    import subprocess
    import sys
    from errata.capacity import Capacity
    held=Capacity(tmp_path).acquire()
    child=subprocess.Popen([sys.executable,'-c',
        'import sys; from errata.capacity import Capacity; slot=Capacity(sys.argv[1]).acquire(); print(bool(slot),flush=True); sys.stdin.read(); slot.release()',
        str(tmp_path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        assert child.stdout.readline().strip()=='True'
        assert Capacity(tmp_path).acquire() is None
        child.communicate('',timeout=3)
        recovered=Capacity(tmp_path).acquire()
        assert recovered
        recovered.release()
    finally:
        held.release()
        if child.poll() is None:
            child.kill()
        child.communicate()
