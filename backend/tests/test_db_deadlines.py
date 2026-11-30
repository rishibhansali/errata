"""Explicit isolated transport stalls; never targets the foundation services."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import time

import psycopg
import pytest

from errata.db import connect
from errata.settings import Settings


@pytest.fixture
def isolated():
    url=os.environ.get('ERRATA_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires isolated migrated PostgreSQL')
    from urllib.parse import urlsplit
    parsed=urlsplit(url)
    if parsed.hostname!='127.0.0.1' or parsed.port!=55432 or parsed.path!='/errata_ingestion_test':
        pytest.skip('pause tests require the dedicated ingestion Compose target')
    return Settings(database_url=url)


@pytest.mark.parametrize('heartbeat', [False,True])
def test_established_query_and_heartbeat_abort_paused_transport(isolated,heartbeat):
    from errata.jobs import claim, heartbeat as renew, fail
    from fastapi.testclient import TestClient
    from errata.api.app import create_app
    from test_ingestion_db import metadata,upload
    compose=['docker','compose','-f','infra/compose.ingestion.yaml']
    target=[]
    with psycopg.connect(isolated.database_url.get_secret_value(),autocommit=True) as monitor:
        blocker=psycopg.connect(isolated.database_url.get_secret_value())
        if heartbeat:
            with TestClient(create_app(isolated)) as client:
                assert upload(client,metadata()).status_code==202
            job=claim(isolated)
            blocker.execute('SELECT id FROM jobs WHERE id=%s FOR UPDATE',(job['id'],))
        def stalled():
            if heartbeat:
                return renew(isolated,job)
            with connect(isolated) as conn:
                target.append(conn.info.backend_pid)
                conn.execute('SELECT pg_sleep(20) /* ingestion deadline regression */')
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='deadline-regression') as pool:
            future=pool.submit(stalled)
            paused=False
            try:
                end=time.monotonic()+3
                while time.monotonic()<end:
                    rows=monitor.execute("SELECT pid FROM pg_stat_activity WHERE state='active' AND pid<>pg_backend_pid() AND (query LIKE 'SELECT pg_sleep(20)%%' OR (query LIKE 'UPDATE jobs SET heartbeat_at%%' AND wait_event_type='Lock'))").fetchall()
                    if rows:
                        target[:]=[r[0] for r in rows]
                        break
                    time.sleep(.01)
                else:
                    pytest.fail('ingestion query did not establish')
                subprocess.run(compose+['pause','database'],check=True,capture_output=True)
                paused=True
                start=time.monotonic()
                with pytest.raises(psycopg.OperationalError,match='client deadline'):
                    future.result(timeout=3)
                assert time.monotonic()-start<3
            finally:
                if paused:
                    subprocess.run(compose+['unpause','database'],check=True,capture_output=True)
                blocker.rollback()
                blocker.close()
                # Ensure a failing regression also cleans its own established query.
                if not future.done():
                    for pid in target:
                        monitor.execute('SELECT pg_terminate_backend(%s)',(pid,))
            end=time.monotonic()+6
            while time.monotonic()<end:
                remaining=monitor.execute('SELECT count(*) FROM pg_stat_activity WHERE pid=ANY(%s)',(target,)).fetchone()[0]
                if not remaining:
                    break
                time.sleep(.05)
            assert remaining==0
        if heartbeat:
            fail(isolated,job,False)
        with connect(isolated) as conn:
            assert conn.execute('SELECT 1 AS recovered').fetchone()['recovered']==1


def test_stalled_worker_heartbeat_stops_child_and_joins_thread(isolated,tmp_path,monkeypatch):
    import threading
    import sys
    from types import SimpleNamespace
    import errata.pdf as pdf
    from errata.worker import run_once
    from fastapi.testclient import TestClient
    from errata.api.app import create_app
    from test_ingestion_db import upload,metadata
    settings=Settings(database_url=isolated.database_url,artifact_root=tmp_path,lease_seconds=3)
    with TestClient(create_app(settings)) as client:
        response=upload(client,metadata())
        assert response.status_code==202
        job_id=response.json()['job_id']
    children=[]
    original_popen=subprocess.Popen
    def slow_child(*args,**kwargs):
        child=original_popen([sys.executable,'-c','import time; time.sleep(60)'],**kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(pdf,'subprocess',SimpleNamespace(Popen=slow_child,run=subprocess.run,DEVNULL=subprocess.DEVNULL))
    compose=['docker','compose','-f','infra/compose.ingestion.yaml']
    with psycopg.connect(isolated.database_url.get_secret_value()) as blocker, psycopg.connect(isolated.database_url.get_secret_value(),autocommit=True) as monitor:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(run_once,settings)
            paused=False
            target=[]
            try:
                end=time.monotonic()+3
                while not children and time.monotonic()<end:
                    time.sleep(.01)
                assert children
                blocker.execute('SELECT id FROM jobs WHERE id=%s FOR UPDATE',(job_id,))
                end=time.monotonic()+3
                while time.monotonic()<end:
                    target=monitor.execute("SELECT pid FROM pg_stat_activity WHERE query LIKE 'UPDATE jobs SET heartbeat_at%%' AND wait_event_type='Lock'").fetchall()
                    if target:
                        break
                    time.sleep(.01)
                assert target
                subprocess.run(compose+['pause','database'],check=True,capture_output=True)
                paused=True
                assert future.result(timeout=4) is True
                assert children[0].poll() is not None
                assert not any(t.name=='errata-heartbeat' for t in threading.enumerate())
            finally:
                if paused:
                    subprocess.run(compose+['unpause','database'],check=True,capture_output=True)
                blocker.rollback()
                for child in children:
                    if child.poll() is None:
                        child.kill()
                    child.wait()
            end=time.monotonic()+6
            while time.monotonic()<end:
                remaining=monitor.execute('SELECT count(*) FROM pg_stat_activity WHERE pid=ANY(%s)',([r[0] for r in target],)).fetchone()[0]
                if not remaining:
                    break
                time.sleep(.05)
            assert remaining==0
    # Restore real parsing; the expired job is recovered under a fresh fence.
    monkeypatch.undo()
    assert run_once(settings)
    with TestClient(create_app(settings)) as client:
        assert client.get('/v1/jobs/'+job_id).json()['status']=='needs_review'
