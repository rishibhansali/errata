# Grouping integration record

November 30, 2026. This is a local unreviewed grouping primitive, not retrieval,
table interpretation, a benchmark or completion of G2. Independent engine and
supplemental integration-test reviews passed with no actionable defects.

## Main-checkout verification

Both worker branches were reviewed locally and integrated using separate
`git merge --no-ff` commits. Coordinator tests in `test_grouping_contract.py`
exercise ten independent original fixtures against the real grouper: exact source
token/UUID coverage, contiguous Unicode spans, explicit inserted separators,
no-cross relationships, bounding boxes, unchanged input, deterministic shuffled
replay, empty pages and useful prose grouping. All 11 checks passed.

`test_grouping_db.py` uploads original synthetic PDFs through the real API and
parser/worker into isolated PostgreSQL, then invokes the actual CLI as a subprocess.
Two text revisions (one rotated), an empty revision, replay, separate derivation
identities, original text and extraction IDs, missing pages and unknown revisions
passed. These tests do not reset or write to the ordinary local store.

Commands run from repository root:

```sh
docker compose -f infra/compose.ingestion.yaml up -d --wait
export ERRATA_DATABASE_URL=postgresql://errata_test:isolated_test_only@127.0.0.1:55432/errata_ingestion_test
export ERRATA_TEST_DATABASE_URL="$ERRATA_DATABASE_URL"
export ERRATA_QUEUE_URL=redis://127.0.0.1:56379/0
export ERRATA_ARTIFACT_ROOT="$PWD/artifacts/ingestion-smoke"
backend/.venv/bin/alembic -c backend/alembic.ini upgrade head
backend/.venv/bin/python -m pytest backend/tests -q -W error
export UV_PYTHON_INSTALL_DIR="$PWD/backend/.python"
export UV_CACHE_DIR="$PWD/backend/.cache/uv"
export UV_PYTHON_BIN_DIR="$PWD/backend/.python-bin"
export UV_PYTHON_INSTALL_BIN=0
backend/.tools/bin/uv run --directory backend --locked python -m hatchling build
.venv/bin/python scripts/check_docs.py
git diff --check
```

Full backend result: **130 passed, no skips**, 21.61 seconds. Both wheel and source
distribution built. Frontend checks from `frontend/`, with
`export PATH="$PWD/.runtime/node-v24.22.3-darwin-arm64/bin:$PATH"`, were `npm test`
(96 passed) and `npm run build` (TypeScript/Vite passed). Documentation and
whitespace checks passed. No frontend/UI behavior changed.

## Established-connection stall smoke

CI follow-up: push job `142373933129` failed the pre-existing frontend manual
recovery test while the parallel PR job passed. The assertion waited for button
existence, which is true while the request is still loading, then prematurely
required it to be enabled. `Ingestion.test.tsx` now holds the request pending,
checks the disabled state, explicitly rejects it and waits for the enabled state.
No application code changed. All 96 frontend tests and the frontend build passed
after this test correction. Backend implementation and its 130-test result are
unchanged; remote CI reruns both suites on the final commit.

The standalone experiment below was saved to `/tmp/errata-grouping-stall.py` and
run with `backend/.venv/bin/python /tmp/errata-grouping-stall.py` from repository
root. It targets only the explicit disposable Compose project/database, holds a
table lock, observes the CLI's established blocked query, pauses that database,
and restores it in `finally`. It never targets the ordinary local store.

Observed result: safe CLI failure in **2.149 seconds**, empty stdout, the generic
stderr diagnostic, then successful database recovery. No rows were changed.
This is one local observation, not a general performance guarantee. Do not run
while another test owns the isolated database or job claims.

## Setup and remaining gates

No new dependency, migration, key or model is required. All prerequisites remain:
the project-local Python/uv environment and locked packages in [AGENTS.md](../AGENTS.md),
Docker Desktop, isolated ports 55432/56379 for tests, migrations and the environment
exports above. Creating real evidence requires the existing ingestion API, worker,
queue and shared absolute artifact root from [ingestion setup](INGESTION_BACKEND.md).
The grouping command itself requires only configured PostgreSQL and an ingested
page, and performs no database writes. Full frontend checks require its documented
local Node/npm runtime and `npm ci`. The ordinary app remains separately configured
on ports 8000/5173 with services 5432/6379.

Independent review covered the engine/CLI and fixtures, followed by the complete
coordinator test/documentation diff at `50593a5`. Both spec and code-quality checks
passed without actionable defects. The reviewer additionally ran 53 targeted
tests, all ten fixtures and 200 seeded preservation/identity probes. Its real-DB
assessment used coordinator evidence rather than repeating service operations.
This is agent code review, not human review of extracted evidence.

[PR #4](https://github.com/rishibhansali/errata/pull/4) is stacked on PR #3;
remote CI confirmation remains pending at this record. Snapshot persistence,
human review records, tokenizer chunking,
models, tables and retrieval remain later work. Learning exercise: trace `−5 µA`
through the numerical fixture and verify that inserted spaces have no source IDs.

## Standalone experiment source

```python
import os
import subprocess
import sys
import time
from uuid import uuid4
import psycopg

url = 'postgresql://errata_test:isolated_test_only@127.0.0.1:55432/errata_ingestion_test'
compose = ['docker', 'compose', '-f', 'infra/compose.ingestion.yaml']
locker = psycopg.connect(url, connect_timeout=3)
observer = psycopg.connect(url, connect_timeout=3, autocommit=True)
assert observer.execute('SELECT current_database(),current_user').fetchone() == ('errata_ingestion_test', 'errata_test')
child = None
paused = False
try:
    locker.execute('LOCK TABLE pages IN ACCESS EXCLUSIVE MODE')
    started = time.monotonic()
    child = subprocess.Popen([sys.executable, '-m', 'errata.grouping_cli', '--version-id',
                              str(uuid4()), '--page-number', '1'],
                             env=dict(os.environ, ERRATA_DATABASE_URL=url),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        waiting = observer.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND wait_event_type='Lock' AND query LIKE '%%FROM pages p JOIN extraction_runs%%'").fetchone()[0]
        if waiting:
            break
        time.sleep(.01)
    else:
        raise AssertionError('CLI never reached established blocked query')
    # Set before invoking pause so finally restores even if client command fails.
    paused = True
    subprocess.run(compose + ['pause', 'database'], check=True, timeout=10)
    out, err = child.communicate(timeout=5)
    elapsed = time.monotonic() - started
    assert child.returncode == 1 and out == '', (child.returncode, out)
    assert err == 'Grouping failed: invalid arguments, evidence, configuration, or unavailable database.\n', err
    assert elapsed < 3.5, elapsed
    print(f'Establishment confirmed; paused-transport CLI exits safely in {elapsed:.3f}s')
finally:
    if paused:
        subprocess.run(compose + ['unpause', 'database'], check=True, timeout=10)
    if child and child.poll() is None:
        child.kill()
        child.communicate(timeout=5)
    locker.close()
    observer.close()
with psycopg.connect(url, connect_timeout=3) as conn:
    assert conn.execute('SELECT 1').fetchone() == (1,)
print('Isolated database recovered; no source data changed')
```
