import os

import pytest

from db_test_support import connect, reset_database, validate_disposable_url


@pytest.fixture(autouse=True)
def clean_application_environment(tmp_path):
    # Separate context: tests using monkeypatch.undo() cannot restore ambient
    # production service exports in the middle of this isolation fixture.
    with pytest.MonkeyPatch.context() as environment:
        for name in tuple(os.environ):
            if (name.startswith('ERRATA_') and name!='ERRATA_TEST_DATABASE_URL') or name.startswith('PG'):
                environment.delenv(name)
        environment.setenv('ERRATA_ARTIFACT_ROOT',str(tmp_path/'artifacts'))
        yield


@pytest.fixture
def disposable_database(clean_application_environment):
    url=os.environ.get('ERRATA_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires ERRATA_TEST_DATABASE_URL for the dedicated migrated test DB')
    validate_disposable_url(url)
    guard=connect(url)
    try:
        guard.autocommit=True
        if not guard.execute('SELECT pg_try_advisory_lock(71321099) AS acquired').fetchone()['acquired']:
            pytest.fail('another test owns the disposable database; run these tests serially')
        reset_database(url)
        try:
            yield url
        finally:
            reset_database(url)
    finally:
        # Closing the session releases the suite lock without a blocking query.
        guard.close()
