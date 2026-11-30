import psycopg
from psycopg.rows import dict_row


def connect(settings):
    if settings.database_url is None:
        raise psycopg.OperationalError('database not configured')
    return psycopg.connect(settings.database_url.get_secret_value(), row_factory=dict_row,
                            connect_timeout=3, options='-c statement_timeout=5000 -c lock_timeout=4000')
