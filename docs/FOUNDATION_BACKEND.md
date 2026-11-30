# Backend foundation

This slice implements health checks only, not ingestion or G1 completion.

## Local runtime workflow

Run from the repository root on macOS/Linux. Preserve the root documentation
environment; all application dependencies and managed runtimes live under backend.
The commands below are the selected workflow, recorded before runtime installation.

```sh
python3 -m venv .venv
mkdir -p backend
python3 -m venv backend/.tools
backend/.tools/bin/python -m pip install --no-cache-dir uv==0.13.10
export UV_PYTHON_INSTALL_DIR="$PWD/backend/.python"
export UV_CACHE_DIR="$PWD/backend/.cache/uv"
export UV_PYTHON_BIN_DIR="$PWD/backend/.python-bin"
export UV_PYTHON_INSTALL_BIN=0
backend/.tools/bin/uv python install 3.12.16
backend/.tools/bin/uv sync --project backend --locked
```

uv uses python-build-standalone builds and supports local storage overrides:
[installation](https://docs.astral.sh/uv/guides/install-python/),
[environment variables](https://docs.astral.sh/uv/reference/environment/).
Verified on macOS arm64 with CPython 3.12.16. No global PATH or runtime
configuration is changed. `backend/.python-version` pins the patch, `pyproject.toml`
restricts application support to 3.12, and `uv.lock` locks transitive versions and
artifact hashes. The root documentation interpreter remains Python 3.14.0.
Repeat the four exports in each new shell before running uv. Dependencies, uv,
caches and Python downloads are ignored by `backend/.gitignore`; no root ignore
change is required. The bootstrap pip install uses no cache outside the project.

## Compatibility and license spike

Selected November 30, 2026 using upstream package metadata and installed on the
runtime above. This verifies the foundation only: ML/PDF compatibility is still
unmeasured, no model or PDF dependencies were installed. Exact direct versions
avoid surprise upgrades; update deliberately and regenerate the lock.

| Component | Selected version | Python support / license / source |
|---|---|---|
| CPython | 3.12.16 | PSF; [Python licensing](https://docs.python.org/3/license.html), [uv managed builds](https://docs.astral.sh/uv/concepts/python-versions/) |
| uv | 0.13.10 | Python ≥3.8 bootstrap; MIT OR Apache-2.0; [metadata](https://pypi.org/project/uv/0.13.10/) |
| FastAPI | 0.165.0 | Python ≥3.11; MIT; [metadata](https://pypi.org/project/fastapi/0.165.0/) |
| pydantic-settings | 2.16.3 | Python ≥3.11; MIT; [metadata](https://pypi.org/project/pydantic-settings/2.16.3/) |
| Pydantic | 2.14.4 (locked transitively) | MIT; [metadata](https://pypi.org/project/pydantic/2.14.4/) |
| Psycopg + binary | 3.3.9 | Python ≥3.10; LGPL-3.0-only; [metadata](https://pypi.org/project/psycopg/3.3.9/), [binary installation](https://www.psycopg.org/psycopg3/docs/basic/install.html) |
| redis-py client | 8.2.0 | Python ≥3.11; MIT; [metadata](https://pypi.org/project/redis/8.2.0/) |
| Uvicorn | 0.55.0 | Python ≥3.11; BSD-3-Clause; [metadata](https://pypi.org/project/uvicorn/0.55.0/) |
| pytest | 9.2.0 | Python ≥3.10; MIT; [metadata](https://pypi.org/project/pytest/9.2.0/) |
| httpx2 | 2.17.0 | Python ≥3.11; BSD-3-Clause; [metadata](https://pypi.org/project/httpx2/2.17.0/) |
| Hatchling | 1.33.0 | Python ≥3.10; MIT; [metadata](https://pypi.org/project/hatchling/1.33.0/) |
| PostgreSQL / pgvector | PostgreSQL 17 image, pgvector 0.8.7 | PostgreSQL License; [Postgres](https://www.postgresql.org/about/licence/), [pgvector](https://github.com/pgvector/pgvector) |
| Valkey server | 8.1.5 Alpine | BSD-3-Clause; [license](https://github.com/valkey-io/valkey/blob/8.1/COPYING) |

Valkey retains permissive server licensing and speaks the Redis protocol needed
for this PING probe. The redis-py client's MIT license is separate from the Redis
server license. Valkey does not yet implement a durable application job workflow.
Psycopg's binary wheel bundles libpq and avoids system package installation;
redistribution must preserve applicable dependency notices. This table is a
direct-dependency review, not an exhaustive transitive license audit.
Compose pins multi-platform image digests retrieved from Docker Hub's tag API;
image download, arm64 execution and fresh-volume initialization passed the follow-up
live smoke recorded below.

## Code path and decisions

`backend/src/errata/api/app.py:create_app` validates settings once, registers the
two contract routes, and runs independent service checks concurrently on each
readiness request. It does not cache success. `settings.py` reads `ERRATA_` variables;
URLs are secret values and validation errors hide input values. Missing URLs are
allowed so the API can explain unready setup, while malformed URLs and timeouts
fail startup. No `.env` is loaded implicitly; the launch command names it explicitly.

`probes.py` opens short-lived async connections. PostgreSQL must authenticate and
find the installed vector extension; Valkey must acknowledge PING. Each probe has
a timeout (default 2 seconds, valid range greater than 0 through 10), plus driver
timeouts and no queue retries. A cancelled database probe closes its disposable
connection before cancelling its shielded query task, avoiding Psycopg's additional
cooperative cancellation waits. Connections close on success or failure. This costs
one connection per check and avoids pool lifecycle complexity before real workload
exists. Responses expose only `ok`/`error`, never exceptions or credentials.

`GET /health/live` is always 200 `{"status":"ok"}` while the API is serving.
`GET /health/ready` is 200 only if both checks pass, otherwise 503, with exactly
`{"status":"ready|not_ready","checks":{"database":"ok|error","queue":"ok|error"}}`.
The frontend proxies same-origin `/api` requests and strips `/api` before forwarding
to this API. No CORS configuration is needed for that setup.

## Services and API setup

Prerequisites: the local runtime workflow above, an installed and **running** Docker
engine with Compose, network access for first dependency/image downloads, and free
loopback ports 5432, 6379 and 8000 (5173 for the separate UI). No provider/API keys,
cloud account, corpus, model downloads or pre-existing database tables are needed.

Copy examples once; do not overwrite an existing local configuration:

```sh
cp infra/.env.example infra/.env
cp backend/.env.example backend/.env
docker compose --env-file infra/.env -f infra/compose.yaml config --quiet
docker compose --env-file infra/.env -f infra/compose.yaml up -d --wait
backend/.venv/bin/python -m uvicorn errata.api.app:create_app --factory --host 127.0.0.1 --port 8000 --env-file backend/.env
```

All required variables are in the examples. Compose requires `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_DB`. API readiness requires `ERRATA_DATABASE_URL`
and `ERRATA_QUEUE_URL`; `ERRATA_PROBE_TIMEOUT_SECONDS` defaults to 2.
The database URL credentials/database must match Compose; URL-encode special
characters in credentials. The examples use explicitly local-only credentials.
Queue authentication is absent in this local slice, with both published service
ports bound to 127.0.0.1. This is not public deployment configuration.

Compose creates persistent named volumes. On a fresh PostgreSQL volume,
`infra/init/001-vector.sql` installs the vector extension; there is no application
schema yet. Initialization runs only for new volumes. If reusing an existing
database, ensure its configured role can connect and an administrator has run
`CREATE EXTENSION IF NOT EXISTS vector;` in the configured database. Changing
Compose credentials does not change credentials already stored in a volume.

Stop the API with Ctrl-C. Stop services while retaining data with:

```sh
docker compose --env-file infra/.env -f infra/compose.yaml down
```

## Tests, build and real smoke

Run these from the repository root after the runtime exports and locked sync:

```sh
backend/.venv/bin/python -m pytest backend/tests -q -W error
backend/.tools/bin/uv run --directory backend --locked python -m hatchling build
.venv/bin/python scripts/check_docs.py
```

The build emits wheel and source archive in `backend/dist/`; inspected archives
contain source and metadata, not local environments, caches or secrets. The build
uses the locked Hatchling and dependencies already installed in the app environment.

With services and API running in another terminal, verify actual driver behavior:

```sh
backend/.venv/bin/python backend/scripts/smoke.py
docker compose --env-file infra/.env -f infra/compose.yaml stop queue
backend/.venv/bin/python backend/scripts/smoke.py --queue error
docker compose --env-file infra/.env -f infra/compose.yaml start queue
backend/.venv/bin/python backend/scripts/smoke.py
docker compose --env-file infra/.env -f infra/compose.yaml stop database
backend/.venv/bin/python backend/scripts/smoke.py --database error
docker compose --env-file infra/.env -f infra/compose.yaml start database
```

Wait for service health after each start, then repeat the default smoke command to
verify recovery. The smoke asserts exact real HTTP bodies/statuses and bounded
readiness latency. Unit tests use controlled probes to cover failure/timeouts and
recovery, mocked external driver boundaries for successful result interpretation,
and real drivers against a reserved non-listening socket for connection refusal.
They cannot establish live PostgreSQL/Valkey interoperability.

## Learning exercise

Follow the queue-stop sequence above. Explain why liveness stays 200 while readiness
becomes 503, and trace the queue result from PING through `check()` to the JSON body.
Then change the timeout in your local backend environment and restart the API;
explain why a timeout is different from a connection refusal. Restore the queue
and verify readiness returns 200 without restarting the API.

## Initial execution record (before Docker startup)

- Clean branch before edits: `rishibhansali/foundation-backend`, base `3db533e`.
- Docker CLI 29.6.2 exists; daemon initially unavailable at desktop-linux socket.
- Root Python urllib TLS certificate lookup failed; upstream metadata was read
  with system curl using certificate verification, not by disabling TLS.
- Ruling: keep execution record here within assigned paths; no additional workers
  or root edits, as required by dispatch. Coordinator owns integration review.
- TDD: first collection found absent implementation; minimal scaffolding produced
  20 expected failing contract/settings tests. After implementation, 20 passed;
  driver result/cleanup tests then failed before driver implementation.
- Final backend suite: **25 passed**, warnings treated as errors.
- Compatibility adjustment: current Starlette deprecated its httpx fallback;
  use upstream-required httpx2 rather than suppressing the warning. Redis's async
  client requires its async Retry type; corrected after its warning identified it.
- Initial `uv build --project backend --no-build-isolation` selected an environment
  without Hatchling. The documented `uv run --directory backend --locked python -m
  hatchling build` explicitly selects the locked application environment and passes:
  `dist/errata_backend-0.1.0.tar.gz` and `dist/errata_backend-0.1.0-py3-none-any.whl`.
- Compose configuration validation passed. `docker compose ... up -d --wait`
  failed because the Docker daemon is stopped; no containers were created.
- Real API boot with `--env-file backend/.env.example` succeeded. Actual HTTP smoke
  with `--database error --queue error` passed: live 200, ready 503, both checks
  error, readiness elapsed 0.004 seconds. This proves unavailable-service handling,
  **not** successful DB/queue connectivity, image initialization or recovery.
- Successful service smoke, individual service stop/recovery, and the combined
  suite/build from the main integration tree remain coordinator acceptance work.
- Proposed root AGENTS/CI updates: preserve Python 3.14 docs venv, add the local
  uv/3.12.16 workflow, locked sync, test/build commands above, and run real service
  smoke using Compose. Root files were not edited. No root ignore changes needed.

## Independent frontend review — November 30, 2026

Reviewed commit `86ac90ce808c624c504e5e559a7356c51d3c1a2f` through `git show`
in the backend worktree against Task 2 and the shared HTTP contract; no frontend
files were edited, installed or executed in this follow-up.

**No actionable correctness, security or coverage findings.** Reviewed
`frontend/src/App.tsx` request cancellation, timeout, retry, status validation,
secret-safe messages and pending workflows; `frontend/vite.config.ts` loopback
binding and `/api` rewriting for dev and preview; tests, CSS/accessibility markup,
runtime instructions, package metadata and lockfile. All 144 resolved lock entries
use the npm registry and include integrity hashes. The sole install-script entry
is optional fsevents, already disclosed by the frontend author.

The nine frontend tests cover the required success, degraded, unavailable and
retry cases plus invalid response, stale status and timeout behavior. Proxy-status
unit cases mock fetch, so they are not independent end-to-end proxy verification;
the author's separate real proxy smoke is recorded in the frontend guide. This
review does not replace coordinator tests/build or browser integration verification.

## Follow-up live service verification — November 30, 2026

Docker Desktop became available (Engine 29.6.2). Using the same existing local
runtime and example environment files, these commands passed against the pinned
images and fresh persistent volumes:

```sh
docker compose --env-file infra/.env.example -f infra/compose.yaml up -d --wait
backend/.venv/bin/python -m uvicorn errata.api.app:create_app --factory --host 127.0.0.1 --port 8000 --env-file backend/.env.example
# In another terminal:
backend/.venv/bin/python backend/scripts/smoke.py
docker compose --env-file infra/.env.example -f infra/compose.yaml stop queue
backend/.venv/bin/python backend/scripts/smoke.py --queue error
docker compose --env-file infra/.env.example -f infra/compose.yaml up -d --wait queue
backend/.venv/bin/python backend/scripts/smoke.py
docker compose --env-file infra/.env.example -f infra/compose.yaml stop database
backend/.venv/bin/python backend/scripts/smoke.py --database error
docker compose --env-file infra/.env.example -f infra/compose.yaml up -d --wait database
backend/.venv/bin/python backend/scripts/smoke.py
backend/.venv/bin/python backend/scripts/smoke_stall.py --compose-file infra/compose.yaml --database-url postgresql://errata:errata-local-only@127.0.0.1:5432/errata --base-url http://127.0.0.1:8000
```

Observed PostgreSQL **17.12** on aarch64, vector extension **0.8.7**, and Valkey
PING **PONG**. Initial readiness was 200 with both checks `ok` in 0.035 seconds.
Stopping queue produced 503 with only queue `error` in 0.008 seconds; restoring it
returned 200 in 0.007 seconds. Stopping database produced 503 with only database
`error` in 0.004 seconds; restoring it returned 200 in 0.019 seconds. Every smoke
checks liveness 200 before and after readiness. The API recovers without restarting.

The coordinator requested an established-query stall regression. The new
`backend/scripts/smoke_stall.py` holds a transaction lock on `pg_extension`, waits
until the real readiness query is blocked on that lock, then pauses the database
container. Its `finally` unpauses the container and rolls back the lock; it checks
liveness during the pause, exact degraded JSON, recovery and absence of leftover
probe sessions. Run this script **only** with this local Compose instance, the
example credentials, port 8000 and default 2-second timeout. It temporarily prevents
database work; do not use it against a shared or production database.

Before the fix the regression failed: readiness took **12.019 seconds**, due to
Psycopg's two additional five-second cancellation waits after the configured
deadline. `probes.py` now shields the query from immediate cancellation, closes
the dedicated connection on cancellation, then cancels and awaits the query task.
After the fix the same real regression passed at **2.015 seconds**, liveness stayed
200, recovery returned 200, and no probe sessions remained. This is a measured
deadline plus event-loop/OS scheduling overhead, not a hard real-time guarantee;
the regression allows one second of scheduling margin (under 3 seconds total).
It must be rerun on driver upgrades. No connection pool or reusable transaction
is involved; aborting this read-only disposable probe loses no application writes.

The previous Docker blocker is resolved. Services are left healthy with data
volumes preserved for coordinator integration; the worker-started API is stopped.
After the cancellation fix, `python -m pytest backend/tests -q -W error` passed
all 25 tests using the backend interpreter; the documented locked Hatchling build
produced both archives, documentation checks passed, and `git diff --check` passed.
No global changes, runtime reinstallation, frontend edits, push or PR occurred.
The remaining gate is coordinator verification of the combined main tree.

## Current regression isolation
The foundation smoke record above is historical. For ongoing stall/crash testing,
use only the dedicated disposable ingestion Compose target and explicit arguments
in [ingestion setup](INGESTION_BACKEND.md). Never pause an ordinary document store.
The stall script no longer accepts omitted targets.
