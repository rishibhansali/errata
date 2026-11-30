# Local ingestion backend

Python 3.12 uses pypdf for strict structural validation
and pypdfium2/PDFium for rendering and text geometry, in a resource-bounded child
process. No ML weights or manufacturer documents are downloaded.

Upstream license verification (2026-11-30):
[pypdf](https://pypi.org/project/pypdf/) is BSD-3-Clause;
[pypdfium2](https://pypdfium2.readthedocs.io/en/stable/readme.html#licensing)
is Apache-2.0/BSD-3-Clause, with BSD-style PDFium and bundled dependency notices.
Preserve the wheel's license notices on redistribution. SQLAlchemy and Alembic
use MIT; Pillow uses the HPND license; python-multipart uses Apache-2.0.
Exact tested versions are recorded in `backend/uv.lock`.

## Implemented scope and execution record

Task 1 supplies upload/list/version/job/retry/page/image/region routes from the
ingestion plan, Alembic migration `0001`, content-addressed filesystem artifacts,
and a separate worker. Successful extraction ends in `needs_review`, never an
automatic human approval. UUID revision identity, source SHA-256, uploader metadata,
parser/config identity, original glyph geometry and crop/rotation are retained.

Ruling: keep the execution ledger in this owned document and perform local review
without helpers because dispatch explicitly prohibits nested workers. Coordinator
review and integrated main-checkout verification remain required.
Ruling: use psycopg SQL for transactional storage and SQLAlchemy only for Alembic's
connection; explicit SQL makes row locks and lease fencing visible for learning.
Ruling: store family provenance on documents for G1; no independent family API or
retrieval joins exist yet. The coordinator must document this actual schema subset.

Dependencies: pypdf 7.2.0, pypdfium2 5.15.2, Pillow 13.0.0, SQLAlchemy 2.1.9,
Alembic 1.20.1, python-multipart 0.0.34. All direct pins are exact; uv locks the
transitive graph. macOS arm64/Python 3.12.16 wheel installation and actual rendering
were verified. No global installations, vendor PDFs, model weights or provider keys.

## Setup and commands

From the repository root, preserve the documentation venv and use the existing
project-local runtime commands:

```sh
python3 -m venv .venv
.venv/bin/python scripts/check_docs.py
python3 -m venv backend/.tools
backend/.tools/bin/python -m pip install --no-cache-dir uv==0.13.10
export UV_PYTHON_INSTALL_DIR="$PWD/backend/.python"
export UV_CACHE_DIR="$PWD/backend/.cache/uv"
export UV_PYTHON_BIN_DIR="$PWD/backend/.python-bin"
export UV_PYTHON_INSTALL_BIN=0
backend/.tools/bin/uv python install 3.12.16
backend/.tools/bin/uv sync --project backend --locked
```

Docker Desktop must be running. The following dedicated Compose project uses its
own PostgreSQL volume and ports 55432/56379; it does not share foundation services.
These credentials are disposable local-test credentials, not deployment secrets.
The database initialization script installs pgvector for existing readiness checks.
No API/provider keys are needed. `/bin/ps` is required by the parser memory watchdog.
The artifact root must be writable, outside Git, and the same for API and worker.

```sh
docker compose -f infra/compose.ingestion.yaml up -d --wait
export ERRATA_DATABASE_URL=postgresql://errata_test:isolated_test_only@127.0.0.1:55432/errata_ingestion_test
export ERRATA_QUEUE_URL=redis://127.0.0.1:56379/0
export ERRATA_ARTIFACT_ROOT="$PWD/artifacts/ingestion-smoke"
export ERRATA_PROBE_TIMEOUT_SECONDS=2
export ERRATA_PARSER_TIMEOUT_SECONDS=60
export ERRATA_LEASE_SECONDS=30
backend/.venv/bin/alembic -c backend/alembic.ini upgrade head
backend/.venv/bin/uvicorn errata.api.app:create_app --factory --host 127.0.0.1 --port 58000
```

In another shell with those same exported variables:

```sh
backend/.venv/bin/python -m errata.worker
```

Use `--once` to claim at most one job and exit. A normal worker polls once per
second when idle. PostgreSQL is authoritative; best-effort Valkey publication is
only a notification, and workers reconcile by polling even if notifications are
lost. At most two valid leases are admitted across all worker processes. Heartbeats
renew every lease/3 seconds; a new claim fences an expired worker with a new UUID.
Expired leases are automatically reclaimed up to three attempts. Other transient
failures require explicit local retry; permanent parser rejection cannot retry.
No service is auto-started, migrated or reset on API import.

Local owner mode requires loopback binding. There is no multi-user authorization
or public deployment support. URLs in metadata are never fetched. The uploader must
personally supply rights approval, reviewer name and permitted uses; neither UI nor
backend should infer approval. An existing content hash within the same document
returns the original revision without changing its metadata. A replay key with
different bytes or canonical metadata returns 409. Keys are retained indefinitely.

## Persistence and limits

Artifacts use SHA-256 keys, fsync, atomic hard-link publication and integrity checks
on reads. Traversal keys are rejected. Artifact bytes are written before the DB
transaction references them. Worker death may leave unreferenced content-addressed
files, but cannot expose a partial revision as complete. No automatic garbage
collection exists yet. Back up both PostgreSQL and the artifact root together.

Publication inserts extraction run, pages, regions and final job status in one
transaction, after checking and locking the current lease token. Page/region IDs
are deterministic for a revision, with DB uniqueness constraints. Database triggers
reject updates to immutable revision/page/region/run records. The API has no edit
or delete route. Storage loss produces unavailable evidence, never a replacement.

PDF bytes are capped at 25,000,000; request bodies have a further 65,536-byte
multipart allowance enforced before spooling, including chunked uploads. Metadata
JSON is capped at 16,000 characters; strings are bounded. Validation rejects wrong
MIME/signature, encrypted files, missing EOF, strict-parser failures and >200 pages.
PDFium and pypdf must agree on page count. Strict parsing is not a formal proof that
every PDF object is well formed. A valid but unsupported PDF can still be rejected.

Validation and rendering run in a subprocess with a parent deadline, 60-second CPU
limit, 64 MB individual output-file limit, 768 MB RSS watchdog and, on Linux,
1.5 GB address-space limit. The macOS RSS watchdog samples approximately every
20 ms and can overshoot briefly; it is not a kernel-enforced memory cap. Render
bounds are 8,000 points per side, 16 million pixels/page, 100 million pixels/document
and 100,000 text characters/document. These additional budgets may reject a PDF
under the upload/page limits. A killed parent can leave its child running until the
child CPU/resource limit; the integration test kills the process group. This is
process/resource isolation, not a filesystem/network sandbox against a native-code
exploit. Keep this single-owner workflow local; hostile public upload is out of scope.

## Extraction and geometry limitations

PDFium supplies character boxes and rendered pixels at scale 1 (72 DPI). Regions
are individual non-whitespace characters, not inferred paragraphs or tables.
No OCR, table/figure/diagram classification, reading-order reconstruction or image
semantics are claimed. Original parser rectangles, crop box, rotation, render size
and `FPDF_PageToDevice` transform identity accompany normalized top-left boxes.
The transform uses actual bitmap dimensions, including fractional page rounding.
All extracted regions are `unreviewed`; empty/scanned pages still render.

`backend/tests/test_ingestion.py::text_pdf` constructs original synthetic Helvetica
text with a crop box and selectable 0/90/180/270-degree rotation. It is a fixture
generator, not a manufacturer corpus or human-reviewed benchmark. Tests confirm
every character overlay contains dark rendered pixels at all rotations. A generated
90-degree overlay was visually inspected: red boxes surround the vertical text.
No human corpus review, table accuracy or G1 release acceptance is claimed.

## Verification and rollback

Only use the integration tests with a dedicated disposable database. They create
records, expire leases, kill a worker process group and test immutable-update
rejection. Do not point them at your personal document store.

```sh
export ERRATA_TEST_DATABASE_URL="$ERRATA_DATABASE_URL"
backend/.venv/bin/python -m pytest backend/tests -q -W error
backend/.tools/bin/uv run --directory backend --locked python -m hatchling build
backend/.venv/bin/python backend/scripts/smoke.py --base-url http://127.0.0.1:58000
backend/.venv/bin/python backend/scripts/smoke_ingestion.py --base-url http://127.0.0.1:58000
backend/.venv/bin/python backend/scripts/smoke_stall.py --compose-file infra/compose.ingestion.yaml --database-url "$ERRATA_DATABASE_URL" --base-url http://127.0.0.1:58000
```

Stop the continuous worker while running tests/smoke: those commands own their job
claims and invoke one-shot workers. Without `ERRATA_TEST_DATABASE_URL`, real-DB tests
are explicitly skipped, so that run is not complete integration verification.
`smoke_ingestion.py` imports original fixture generators from the tests and needs
the locked development environment, not just a wheel installation.

Alembic `downgrade base` is destructive: it drops all G1 evidence/job tables. Stop
API/workers, back up PostgreSQL and artifacts, and use it only for a disposable test
database or an explicitly approved restore. To rehearse on the isolated database:

```sh
backend/.venv/bin/alembic -c backend/alembic.ini downgrade base
backend/.venv/bin/alembic -c backend/alembic.ini upgrade head
```

It leaves artifact files in place. A real rollback restores the paired DB/artifact
backup. After stopping this task's API/worker, isolated service cleanup is:
`docker compose -f infra/compose.ingestion.yaml down` (keeps the test volume).

Verification observed during implementation: 50 backend tests passed with real
PostgreSQL, including concurrent duplicate uploads, two-lease admission, stale
publication rejection, bounded retries and SIGKILL/restart producing 200 pages and
exactly one extraction run. Real HTTP smoke passed all upload/evidence routes.
Established stalled-query smoke against port 55432 returned readiness 503 in 2.024s,
kept liveness 200, recovered to readiness 200 and left no probe sessions. Backend
wheel and source-distribution builds passed.
Alembic downgrade-to-base and upgrade-to-head rehearsal passed on the disposable
database, followed by another 50/50 backend run. The unchanged frontend was installed
using the verified local Node archive: `npm ci`, `npm test` (9/9), and `npm run build`
all passed. npm reported optional fsevents install scripts unapproved; no approval or
global installation was performed. Documentation checks passed for 16 Markdown files
and `git diff --check` passed.

Incident: an initial invocation of the old `smoke_stall.py` supplied isolation flags
that the old script silently ignored. It briefly paused the foundation database,
then its finally block unpaused it and verified readiness recovery. This violated
the dispatch's isolation instruction; no persistent data change was made. The
script now requires explicit compose/database/base-URL arguments and rejects missing
or unknown arguments. Subsequent stall verification used only the isolated project.

## Learning exercise and coordinator follow-up

Generate/upload two synthetic rotations under the same publisher document ID with
revision labels A and B. Compare their SHA-256/version IDs, replay one upload key,
then change its title and observe 409. Stop a worker during a 200-page job, wait for
its lease, restart it, and explain why the new lease token prevents stale publication.
Trace one region through page → immutable version → original artifact hash.

Coordinator-owned updates proposed: describe these implemented API routes and image
route in `docs/API.md`; document actual G1 tables (including `upload_keys`, UUID lease
tokens, embedded family metadata, one-based pages and atomic extraction runs) in
`docs/SCHEMA.md`; add migration/worker/artifact env commands to root setup/AGENTS;
update old stalled-smoke examples with required explicit flags; add real migration
integration coverage to CI. Frontend browser inspection and all checks from the
integrated main checkout remain coordinator responsibilities. No public deployment,
push or PR was performed by this worker.

Owned files delivered: `backend/.env.example`, `backend/pyproject.toml`,
`backend/uv.lock`, `backend/alembic.ini`, `backend/migrations/env.py`,
`backend/migrations/versions/0001_ingestion.py`, `backend/src/errata/settings.py`,
`backend/src/errata/api/app.py`, `backend/src/errata/api/ingestion.py`,
`backend/src/errata/artifacts.py`, `backend/src/errata/db.py`,
`backend/src/errata/jobs.py`, `backend/src/errata/pdf.py`,
`backend/src/errata/pdf_child.py`, `backend/src/errata/worker.py`,
`backend/tests/test_ingestion.py`, `backend/tests/test_ingestion_db.py`,
`backend/scripts/smoke_ingestion.py`, `backend/scripts/smoke_stall.py`,
`infra/compose.ingestion.yaml`, and this guide.
