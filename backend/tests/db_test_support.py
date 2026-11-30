"""Destructive test cleanup is restricted to the dedicated local test database."""
import time
from urllib.parse import urlsplit

from errata.db import DeadlineConnection
from psycopg.rows import dict_row


def validate_disposable_url(url):
    try:
        parsed=urlsplit(url)
        permitted=(parsed.scheme=='postgresql' and parsed.hostname=='127.0.0.1'
                   and parsed.port==55432 and parsed.username=='errata_test'
                   and parsed.path=='/errata_ingestion_test'
                   and not parsed.query and not parsed.fragment)
    except ValueError:
        permitted=False
    if not permitted:
        raise ValueError('test reset requires the exact disposable ingestion database target')


def connect(url):
    validate_disposable_url(url)
    connection=DeadlineConnection.connect(
        url,hostaddr='127.0.0.1',port=55432,user='errata_test',
        dbname='errata_ingestion_test',connect_timeout=3,row_factory=dict_row,
        options='-c search_path=public -c statement_timeout=2000 -c lock_timeout=1500')
    connection.deadline=time.monotonic()+2
    return connection


def reset_database(url):
    # Validate before calling the connector: URL options cannot redirect cleanup.
    validate_disposable_url(url)
    with connect(url) as connection:
        identity=connection.execute('SELECT current_database() AS db, current_user AS owner').fetchone()
        if identity!={'db':'errata_ingestion_test','owner':'errata_test'}:
            raise ValueError('connected database is not the disposable ingestion target')
        # Explicit qualified list, no CASCADE: unrelated tables/extensions and the
        # Alembic migration version remain intact, unexpected foreign keys fail safe.
        connection.execute('TRUNCATE TABLE public.regions, public.pages, public.extraction_runs, '
                           'public.upload_keys, public.jobs, public.document_versions, public.documents')
