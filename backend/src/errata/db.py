import psycopg
from psycopg.rows import dict_row
import time


class DeadlineConnection(psycopg.Connection):
    """Abort the local libpq socket on deadline; no cancellation round trip.

    Psycopg 3.3.9 exposes timeout on Connection.wait. A server-side statement
    timeout cannot wake a client whose established transport has stalled.
    """
    deadline = None
    cancelled = None

    def wait(self, gen, interval=0.1, timeout=None):
        remaining = self.deadline - time.monotonic() if self.deadline else 2
        if remaining <= 0 or (self.cancelled and self.cancelled.is_set()):
            self.close()
            gen.close()
            raise psycopg.OperationalError('ingestion database client deadline exceeded')
        try:
            return super().wait(gen, interval=interval,
                                timeout=min(remaining, timeout) if timeout is not None else remaining)
        except psycopg.errors._WaitTimeout:
            # close/PGconn.finish terminates this operation locally even while
            # PostgreSQL is paused. Never wait for cancel acknowledgement.
            self.close()
            raise psycopg.OperationalError('ingestion database client deadline exceeded') from None


def connect(settings, *, cancelled=None):
    if settings.database_url is None:
        raise psycopg.OperationalError('database not configured')
    conn = DeadlineConnection.connect(settings.database_url.get_secret_value(), row_factory=dict_row,
                            connect_timeout=3, options='-c statement_timeout=5000 -c lock_timeout=4000')
    conn.deadline = time.monotonic() + 2
    conn.cancelled = cancelled
    return conn
