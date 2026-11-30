import pytest

from errata.settings import Settings


def test_application_exports_are_not_implicit_test_dependencies():
    settings=Settings()
    assert settings.database_url is None
    assert settings.queue_url is None
    assert settings.lease_seconds==30
    assert settings.parser_timeout_seconds==60


@pytest.mark.parametrize('url', [
    'postgresql://errata:password@127.0.0.1:5432/errata',
    'postgresql://errata_test:password@localhost:55432/errata_ingestion_test',
    'postgresql://errata_test:password@127.0.0.1:55432/personal',
    'postgresql://owner:password@127.0.0.1:55432/errata_ingestion_test',
    'postgresql://errata_test:password@127.0.0.1:55432/errata_ingestion_test?hostaddr=192.0.2.1',
    'postgresql://errata_test:password@127.0.0.1:55432/errata_ingestion_test#fragment',
    'postgresql://errata_test:password@127.0.0.1:invalid/errata_ingestion_test',
])
def test_reset_rejects_other_targets_before_connecting(url,monkeypatch):
    import db_test_support
    def forbidden(*args,**kwargs):
        pytest.fail('unsafe reset attempted a connection')
    monkeypatch.setattr(db_test_support,'connect',forbidden)
    with pytest.raises(ValueError,match='disposable'):
        db_test_support.reset_database(url)


def test_reset_clears_queued_jobs_and_preserves_migration(disposable_database,tmp_path):
    from fastapi.testclient import TestClient
    from errata.api.app import create_app
    from db_test_support import connect,reset_database
    from test_ingestion_db import upload,metadata
    settings=Settings(database_url=disposable_database,queue_url=None,artifact_root=tmp_path)
    with connect(disposable_database) as conn:
        assert conn.execute('SELECT count(*) AS n FROM public.jobs').fetchone()['n']==0
        migration=conn.execute('SELECT version_num FROM public.alembic_version').fetchone()
    with TestClient(create_app(settings)) as client:
        assert upload(client,metadata()).status_code==202
    with connect(disposable_database) as conn:
        assert conn.execute("SELECT count(*) AS n FROM public.jobs WHERE status='queued'").fetchone()['n']==1
    reset_database(disposable_database)
    with connect(disposable_database) as conn:
        assert conn.execute('SELECT count(*) AS n FROM public.jobs').fetchone()['n']==0
        assert conn.execute('SELECT count(*) AS n FROM public.documents').fetchone()['n']==0
        assert conn.execute('SELECT version_num FROM public.alembic_version').fetchone()==migration
