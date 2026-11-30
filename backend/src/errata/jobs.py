from uuid import uuid4
from errata.db import connect


def claim(settings):
    with connect(settings) as conn:
        # All claims serialize around the global two-slot admission check.
        conn.execute('SELECT pg_advisory_xact_lock(71321002)')
        conn.execute("UPDATE jobs SET status='failed',stage='failed',safe_error='Worker lease expired after maximum attempts',retryable=false WHERE status='running' AND lease_until<=now() AND attempts>=3")
        active = conn.execute("SELECT count(*) AS n FROM jobs WHERE status='running' AND lease_until>now()").fetchone()['n']
        if active >= 2:
            return None
        row = conn.execute("SELECT id FROM jobs WHERE attempts<3 AND (status='queued' OR (status='running' AND lease_until<=now())) ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1").fetchone()
        if not row:
            return None
        return conn.execute("UPDATE jobs SET status='running',stage='rendering',attempts=attempts+1,lease_token=%s,lease_until=now()+%s*interval '1 second',heartbeat_at=now(),safe_error=NULL,retryable=false WHERE id=%s RETURNING *",
                            (uuid4(),settings.lease_seconds,row['id'])).fetchone()


def heartbeat(settings, job):
    with connect(settings) as conn:
        return bool(conn.execute("UPDATE jobs SET heartbeat_at=now(),lease_until=now()+%s*interval '1 second' WHERE id=%s AND lease_token=%s AND status='running' AND lease_until>now() RETURNING id",
                                 (settings.lease_seconds,job['id'],job['lease_token'])).fetchone())


def fail(settings, job, retryable):
    with connect(settings) as conn:
        return bool(conn.execute("UPDATE jobs SET status='failed',stage='failed',safe_error='Processing failed; source evidence has not been published',retryable=(%s AND attempts<3),lease_until=NULL WHERE id=%s AND lease_token=%s AND status='running' AND lease_until>now() RETURNING id",
                                 (retryable,job['id'],job['lease_token'])).fetchone())
