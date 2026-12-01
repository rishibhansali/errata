# Original grouping geometry fixtures

Task 2 of the [grouping plan](superpowers/plans/2026-11-30-grouping.md).
These are original handcrafted, unreviewed synthetic inputs, with no vendor text,
PDF downloads or human correctness review. They are not a benchmark and do not
validate PDF extraction, page rotation transforms, table semantics or G2.

## Fixture format and consumer obligations

Each JSON contains `name`, `description`, `provenance`, `page` and `expected`.
Pass only `page` to `group_page`; its fields follow the shared interface exactly.
All UUIDs are deterministic UUIDv5 names under the DNS namespace with prefix
`errata.original.grouping.<case>.`, followed by `version`, `page`, `extraction`
or `region.<ordinal>`. These are fixture identities, not claims about real parser
identity generation. Every page has non-square point dimensions. Boxes are
normalized top-left rendered coordinates, with geometry authored in points and
then divided by the corresponding width or height.

`must_preserve_tokens` lists every source token in input-list order, including
duplicates. This is a multiset preservation requirement, not a reading-order
oracle: output order is governed by geometry. For each copied member, resolve its
UUIDs in the original page and compare the exact concatenated text to the output
half-open code-point slice. Count each source ID exactly once across all units.
Substring checks alone are insufficient (one `A` could hide a dropped second
`A`). Require complete contiguous span coverage and empty IDs on inserted spaces
and newlines. Preserve Unicode verbatim, including composed/decomposed distinctions.

`must_not_share_unit` contains pairs of source UUIDs that must never occur in one
unit. It does not prescribe a threshold, unit ID, complete partition, number of
units, or a minimum amount of merging. Conservative singleton output can satisfy
this corpus; engine tests must separately prove useful prose grouping and inferred
separators. Pair membership must be checked across **all** copied spans in a unit,
not merely adjacent spans. Empty-page output must have zero units.

## Cases and intended layout

| File under `backend/tests/fixtures/grouping/` | Intent |
|---|---|
| `plain_prose.json` | Two short prose lines with deliberately omitted whitespace; preserve letters while permitting inferred spaces/newlines. |
| `two_columns.json` | Aligned left and right prose with a wide gutter; every cross-column pair stays separate. |
| `table_gaps.json` | Two rows and three widely separated cells per row; every cross-cell pair stays separate, including across rows. No header/value relationship is inferred. |
| `overlaps.json` | Two coincident conflicting glyphs and a distant caption; ambiguous glyphs stay separate. |
| `ligatures.json` | Separate source tokens `fi`, `ﬁ` and decomposed `é`; one source token can span multiple code points. |
| `numerical_symbols.json` | ASCII hyphen-minus, mathematical minus, micro sign, Greek mu, comparators and raised `²`; no unit or numeric normalization. |
| `wrapped_hyphen.json` | `low-` followed by `noise` on the next line; preserve the hyphen even if the grouper separates lines. |
| `rotated_cropped.json` | A 720×360-point rendered crop, already normalized, with horizontal text and two separate columns. It supplies no native rotation/crop metadata because those are outside the shared input. |
| `empty_page.json` | A valid portrait page with no evidence; nothing may be invented. |
| `boundary_boxes.json` | Nondegenerate glyph boxes exactly touching top-left and bottom-right page boundaries; distant corner tokens stay separate. |

The table and column separations follow deliberately large visible gaps, not
arbitrary numerical cutoff assertions. Landscape geometry makes x/y scale factors
materially different; consumers must multiply each coordinate by its own axis
dimension before using point-based gap or aspect comparisons. This creates useful
aspect-ratio regression inputs but does not prove every wrong normalization will
be caught without actual engine behavior tests.

## Integrity test scope and risks

`backend/tests/test_grouping_fixtures.py` imports no grouping implementation. It
checks the required case inventory, UUID validity and global uniqueness, finite
positive non-square dimensions, nonempty text tokens, normalized positive-area
boxes, valid pair references without self/duplicate pairs, exact source token
inventory, provenance labels and special symbol/boundary coverage.

The provenance assertion checks metadata consistency; it is not external evidence
of authorship or human review. Source geometry is synthetic and intentionally
simple. It does not model font metrics, baseline estimation, arbitrary skew,
vertical writing, complex merged cells, reading-order ambiguity or real parser
omissions. A source-preserving algorithm can still group semantically unrelated
tokens, and preserved numbers do not establish units, conditions or applicability.
Use real rendered-page review before promoting numerical evidence.

## Execution record

Owner identity verified locally: `Rishi <rishi.jaguars@gmail.com>`; starting worktree
was clean on `rishibhansali/grouping-fixtures`. No subagents, service operations,
production implementation, shared-file changes, push or PR were performed.

Fixture/test implementation commit: `60ccc8bee213ea6d07256cbe4aa44b001c9f0155`
(`test: add original adversarial grouping geometry fixtures`). A subsequent
documentation-only commit records this identifier; integrate the branch tip so
the report and fixtures travel together.

Files changed (repo-relative):

- `backend/tests/fixtures/grouping/plain_prose.json`
- `backend/tests/fixtures/grouping/two_columns.json`
- `backend/tests/fixtures/grouping/table_gaps.json`
- `backend/tests/fixtures/grouping/overlaps.json`
- `backend/tests/fixtures/grouping/ligatures.json`
- `backend/tests/fixtures/grouping/numerical_symbols.json`
- `backend/tests/fixtures/grouping/wrapped_hyphen.json`
- `backend/tests/fixtures/grouping/rotated_cropped.json`
- `backend/tests/fixtures/grouping/empty_page.json`
- `backend/tests/fixtures/grouping/boundary_boxes.json`
- `backend/tests/test_grouping_fixtures.py`
- `docs/GROUPING_FIXTURES.md`

Commands and observed results, November 30, 2026:

| Command | Result |
|---|---|
| `git status --porcelain`, `git config user.name`, `git config user.email` | Clean initial state; owner identity above. |
| `python3 -m venv .venv` | Passed. |
| `python3 -m venv backend/.tools` | Passed. |
| `backend/.tools/bin/python -m pip install --no-cache-dir uv==0.13.10` | Passed; local tools venv only. |
| `backend/.tools/bin/uv python install 3.12.16` | Passed with documented UV exports; local runtime. |
| `backend/.tools/bin/uv sync --project backend --locked` | Passed; 40 packages installed from existing lock, no dependency changes. |
| `env -u ERRATA_TEST_DATABASE_URL backend/.venv/bin/python -m pytest backend/tests/test_grouping_fixtures.py -q -W error --tb=short` | RED: 12 failures, each due to a missing original geometry fixture assertion; observed before adding JSON files. |
| `env -u ERRATA_TEST_DATABASE_URL backend/.venv/bin/python -m pytest backend/tests/test_grouping_fixtures.py -q -W error` | GREEN: 12 passed after fixture creation. |
| `env -u ERRATA_TEST_DATABASE_URL backend/.venv/bin/python -m pytest backend/tests -q -W error` | 67 passed, 10 skipped; complete DB suite gate remains open. |
| `backend/.tools/bin/uv run --directory backend --locked python -m hatchling build` | Passed, sdist and wheel produced with documented UV exports. |
| `.venv/bin/python scripts/check_docs.py` | Passed: 21 Markdown files; documentation check, not application tests. |
| `git diff --check` | Passed. |

Additional integrity mutation experiment: temporarily altered `two_columns.json`
one defect at a time and ran `backend/.venv/bin/python -m pytest
backend/tests/test_grouping_fixtures.py::test_fixture_contract_and_source_references[two_columns]
-q -W error --tb=no` through a subprocess (no shell glob expansion). Out-of-page
coordinates, duplicated region UUID, dangling separation UUID, and dropped expected
token each produced **1 failed**. Original bytes were restored in `finally`; no
mutation remains. This checks the integrity tests' sensitivity, not the engine.

The 10 skips all reported `requires ERRATA_TEST_DATABASE_URL for the dedicated
migrated test DB`: `test_db_deadlines.py:18` (two cases) and `:80` (one),
`test_ingestion_db.py:34`, `:61`, `:84`, `:111`, `:136`, `:182` (one each), and
`test_test_isolation.py:32` (one). No DB connection or service smoke was attempted.

Ruling: explicitly remove `ERRATA_TEST_DATABASE_URL` from test subprocesses, because
this worker has no assigned service and existing fixtures can reset a database.
The cost is the disclosed 10 DB skips, to be covered by the coordinator. Frontend
tests/build, real engine consumption, DB smoke and main-checkout gates were not run
here; they are assigned to coordinator integration. No other scope deviations or
shared-file change requests. The fixture authoring helper was an ephemeral local
standard-library script; the committed JSON is the fixture source of truth.

## Setup and coordinator handoff

No new dependencies or user configuration are introduced. Reproduction uses the
existing project-local environments from [AGENTS.md](../AGENTS.md): root docs venv,
backend `.tools` venv with uv 0.13.10, uv-managed Python 3.12.16 and locked backend
dependencies. Export `UV_PYTHON_INSTALL_DIR="$PWD/backend/.python"`,
`UV_CACHE_DIR="$PWD/backend/.cache/uv"`,
`UV_PYTHON_BIN_DIR="$PWD/backend/.python-bin"`, `UV_PYTHON_INSTALL_BIN=0` from root
before uv commands. Network is needed for initial runtime/package setup, not for
fixture tests. No model or corpus artifacts are needed.

The coordinator still owns these checks after integration:

1. Add `backend/tests/test_grouping_contract.py` using the real engine and the
   membership rules above. Check input immutability, every source UUID/token,
   no-cross pairs, empty output, warnings/unreviewed status, and deterministic
   replay under reversed or shuffled input. Confirm differing page dimensions
   are used correctly; do not treat these integrity tests as engine verification.
2. Run the full backend suite with `ERRATA_TEST_DATABASE_URL` set to the dedicated
   migrated disposable database; worker-local DB skips cannot pass that gate.
   Existing prerequisites are Docker Desktop, isolated Compose ports 55432/56379,
   `ERRATA_DATABASE_URL`, `ERRATA_QUEUE_URL`, shared absolute
   `ERRATA_ARTIFACT_ROOT`, POSIX flock and `/bin/ps`, Alembic upgrade, and coordinated
   exclusive job claims. Follow [ingestion setup](INGESTION_BACKEND.md); do not
   reset the ordinary local store.
3. Run a real isolated CLI ingestion smoke and compare IDs to stored evidence;
   confirm replay, revision scope, empty and missing pages, and safe errors.
4. Run documentation checks, backend/frontend suites and both builds from the
   main checkout. Frontend requires local Node 24.22.3/npm 11.19.1 and `npm ci`
   per [frontend setup](FOUNDATION_FRONTEND.md). No UI changes are supplied here.
5. Review, integrate this task with `git merge --no-ff`, and clean up the merged
   worktree/branch. Any shared documentation edits belong to the coordinator.

Learning exercise: find the source UUIDs for `−5 µA` in the numerical fixture;
trace each copied token through output offsets, distinguishing the inserted space
from source evidence. Shuffle the input list, rerun the real engine and explain
why the source IDs and deterministic result remain stable while changing page
identity must change the derivation identity.
