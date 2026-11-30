"""Real paused-query regression. Requires example Compose services and a running API.

Temporarily locks pg_extension, pauses PostgreSQL after readiness waits on the
lock, and always unpauses/rolls back. Run only against this local development DB.
"""

import concurrent.futures
import argparse
import subprocess
import time

import psycopg

from smoke import request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compose-file', required=True)
    parser.add_argument('--database-url', required=True)
    parser.add_argument('--base-url', required=True)
    args = parser.parse_args()
    compose = ["docker", "compose", "--env-file", "infra/.env.example", "-f", args.compose_file]
    url = args.database_url
    base = args.base_url
    with psycopg.connect(url) as blocker, psycopg.connect(url, autocommit=True) as monitor:
        with concurrent.futures.ThreadPoolExecutor() as executor:
            paused = False
            try:
                blocker.execute("LOCK TABLE pg_extension IN ACCESS EXCLUSIVE MODE")
                start = time.monotonic()
                pending = executor.submit(request, base + "/health/ready")
                deadline = start + 1.5
                while time.monotonic() < deadline:
                    waiting = monitor.execute(
                        "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                        "AND query = %s",
                        ("SELECT extversion FROM pg_extension WHERE extname = 'vector'",),
                    ).fetchone()[0]
                    if waiting:
                        break
                    time.sleep(0.02)
                else:
                    raise AssertionError("Readiness never reached the established query")
                subprocess.run(compose + ["pause", "database"], check=True)
                paused = True
                live_start = time.monotonic()
                assert request(base + "/health/live") == (200, {"status": "ok"})
                assert time.monotonic() - live_start < 1
                status, payload = pending.result(timeout=15)
                elapsed = time.monotonic() - start
                assert (status, payload) == (503, {
                    "status": "not_ready", "checks": {"database": "error", "queue": "ok"}
                })
                print(f"Established paused query: ready=503 elapsed={elapsed:.3f}s; liveness=200")
            finally:
                if paused:
                    subprocess.run(compose + ["unpause", "database"], check=True)
                blocker.rollback()
            # Both server-side sessions from the probe and cancellation must end.
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                remaining = monitor.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE query = %s",
                    ("SELECT extversion FROM pg_extension WHERE extname = 'vector'",),
                ).fetchone()[0]
                if remaining == 0:
                    break
                time.sleep(0.05)
            assert remaining == 0, "Readiness leaked a database session"
            assert request(base + "/health/ready")[0] == 200
            assert elapsed < 3, f"Default 2s probe exceeded 1s scheduling allowance: {elapsed:.3f}s"
            print("PASS recovered readiness=200; no remaining probe database sessions")


if __name__ == "__main__":
    main()
