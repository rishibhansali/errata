# Deterministic grouping engine

This slice derives unreviewed text units from immutable character evidence. It
does not implement persistence, snapshots, retrieval, review, models or APIs.
The binding interface is the [grouping plan](superpowers/plans/2026-11-30-grouping.md).
Synthetic tests do not establish extraction accuracy or human review.

## Design and thresholds

`errata.grouping.group_page(page, *, config=None)` is independent of DB ordering.
Coordinates are normalized rendered-page coordinates; comparisons multiply x by
page width and y by page height, in points. Rotation/crop must already be applied.
No Unicode normalization, stripping, case conversion, dehyphenation or numeric
conversion occurs. Tokens are indivisible; an oversized token rejects the page.
Every copied member maps one original UUID and exact original string. Inferred
spaces/newlines carry empty membership and half-open Unicode code-point offsets.

Geometry is heuristic, not semantic reading-order recognition. Overlapping boxes
remain singleton units; all layout is warned and unreviewed. Text orientation
cannot be proved from a box alone. Dense, ambiguous geometry may fail explicitly.

The returned configuration freezes these defaults. Resource limits can only be
lowered; positive geometry ratios can only be lowered; the paragraph minimum can
only be raised (maximum 1000). Booleans, unknown keys and nonfinite values fail.

| Configuration | Default | Meaning |
|---|---:|---|
| `max_regions` | 100000 | Maximum input regions |
| `max_unit_chars` | 1000 | Maximum code points per unit and indivisible token |
| `max_total_chars` | 1000000 | Maximum source code points per page |
| `max_active_regions` | 128 | Maximum simultaneously y-overlapping boxes in the sweep |
| `line_center_height` | 0.25 | Line center distance from fixed first-token anchor, in median glyph heights |
| `space_gap_height` | 0.2 | Minimum horizontal gap for an inferred space |
| `max_gap_height` | 0.75 | Maximum horizontal gap allowed within a line segment |
| `paragraph_gap_height` | 0.5 | Maximum positive interline vertical gap |
| `paragraph_align_height` | 0.25 | Maximum displacement of either left or right line edge |
| `min_paragraph_chars` | 3 | Minimum source code points in each line before newline joining |

The space threshold cannot exceed the maximum gap. Median height comes from all
validated boxes, in physical points. A y-interval sweep identifies every positive
area overlap, including cross-line overlaps; overlapping tokens are singleton
units with `overlapping_geometry`. Touching edges alone are not overlap. Sorted
center bands use fixed anchors, then x order with geometry/UUID tie breaks.
Large gaps split rows and add `segmented_row`; those segments cannot join other
lines. Short lines add `short_line_isolated` and cannot join other lines. Newline
joining requires a single unambiguous segment on both rows and aligned edges.
Spaces are never inserted next to existing source whitespace. A unit-size split
adds `unit_size_limit`, drops only the proposed inferred separator at that boundary,
and retains the complete source token. No source token is split or lost.

Validation bounds page dimensions to [0.000001, 1000000] points, page numbers to
[1, 2147483647], and boxes to positive-area normalized [0,1] coordinates. Source
UUID spelling is retained, but UUID equality detects duplicate case variants.
Malformed Unicode surrogates are rejected because canonical JSON must be UTF-8.
Canonical evidence sorts regions by UUID; numeric geometry uses finite floats.
SHA-256 covers canonical evidence and configuration separately. UUIDv5 derives
the run from algorithm version and both hashes, then each unit from the run and
its canonical content. JSON uses sorted keys, compact separators, UTF-8, no NaN.
Changed text, geometry, page dimensions, identity or configuration changes run IDs.

CPU is O(n log n + n*a), where a is at most 128 active regions; working memory is
O(n + source text + output), including sorting and canonical serialization copies.
The ceiling is explicit, not a measured latency/RSS promise. Crowded normal prose
with more than 128 y-overlapping glyph boxes can be rejected too. This deliberate
limit can be revisited in a versioned algorithm after measurement.

## Read-only CLI

```sh
backend/.venv/bin/python -m errata.grouping_cli --version-id UUID --page-number 1
```

The CLI uses `Settings` and `db.connect`; it never chooses a latest revision. A
repeatable-read, read-only transaction looks up the page and extraction run,
preflights text-region counts, total text length, largest token and box size, then
fetches at most 100001 rows. Boxes serialized beyond 256 bytes are rejected before
materialization; source text is bounded to one million code points and each token
to 1000. The aggregate may scan the page but shares the DB deadline. Every fetched
text region must carry the page revision's extraction run. Non-text regions are
filtered as required by the shared contract. Empty pages retain extraction identity.

Existing DB limits are reused unchanged: connect timeout 3 seconds, client deadline
2 seconds after connection, statement timeout 5 seconds and lock timeout 4 seconds.
The client deadline covers transaction exit as well as queries; the connection is
closed on a stalled established transport. No new timeout framework is introduced.
These are existing libpq/connection limits, not a new guarantee about DNS or every
possible multi-host connection string. Grouping runs after the transaction closes.
Output is one canonical JSON line; invalid arguments/settings/evidence or DB errors
produce a generic stderr message, exit 1 and no evidence/credentials in diagnostics.
`--help` is argparse's ordinary exit-0 help path. There is no CLI config-file input.

## Source correctness limits

No semantic distinction between prose, compact tables, formulas and diagrams can
be established from character boxes alone. The engine splits visible large gaps,
overlaps and short vertical stacks, but tightly packed table cells or longer
vertical tokens can still resemble prose. Superscripts may become separate lines;
ligatures and multi-code-point tokens remain exact, not decomposed. Existing
discarded whitespace cannot be recovered, only explicitly inferred. Every unit
and run therefore carries `inferred_layout`, `orientation_unverified` and
`unreviewed`; none is automatically eligible as verified numerical evidence.
Physical rendered dimensions must match the already transformed coordinates.
The engine does not validate parser transforms against a rendered image.
Unit size is Unicode code points, not tokenizer wordpieces. All fixtures and
tests here are original synthetic examples, not manufacturer benchmark evidence.

## Execution ledger

Implementation and tests commit: `c53fb2f0b2abea8044f5878b9987a628af1ea737`.
The following documentation-only commit records that immutable implementation
reference; the worker completion message supplies the final branch tip.

Pre-flight: Task 1 produces the shared dictionary contract consumed by Task 2
fixtures and Task 3 integration; no interface conflict found. Only Task 1 is
implemented here. The user prohibits shared-file edits and nested workers, so
skill bookkeeping lives in this owned guide and independent review is left to
the coordinator rather than launching a reviewer or modifying the plan.

Git identity verified: Rishi, `rishi.jaguars@gmail.com`; initial worktree clean.
Documentation baseline: `.venv/bin/python scripts/check_docs.py` passed (20 files).
First targeted pytest attempt occurred while environment setup was still running
and failed with `No module named pytest`; this is an environment failure, not a
TDD behavioral failure.

Observed initial RED: targeted pytest failed collection with missing
`errata.grouping` and `errata.grouping_cli` (2 errors), before either production
module existed; two standard-library module-presence assertions also failed.
Initial GREEN: 32 targeted tests passed. Follow-up RED: vertical character stack
joined as `A\nB\nC`, and the oversized-DB test reached forbidden fetchall (2 failed,
36 passed). Root causes were paragraph eligibility without a length floor and
validation after materialization; the eligibility floor and aggregate preflight
fixed both (38 passed). Final configuration RED: huge integer geometry threshold
raised OverflowError and configurable paragraph minimum was absent (2 failed,
30 passed); numeric validation now converts overflow to ValueError and the minimum
is frozen in the returned config.

Initial full backend run: 93 passed, 10 skipped. Skips were the three
`test_db_deadlines.py` cases, six `test_ingestion_db.py` cases and one
`test_test_isolation.py` case, all requiring `ERRATA_TEST_DATABASE_URL` for the
dedicated migrated database. Backend sdist/wheel build and docs check passed.
Final verification: `backend/.venv/bin/python -m pytest backend/tests -q -W error`
passed **96 tests, 10 skipped**, in 1.92 seconds. The 41 engine/CLI tests are
included in that count. `backend/.tools/bin/uv run --directory backend --locked
python -m hatchling build` passed, producing both sdist and wheel.
`.venv/bin/python scripts/check_docs.py` passed for 21 Markdown files.

A real negative CLI run used
`ERRATA_DATABASE_URL=postgresql://grouping_test:unused@127.0.0.1:1/grouping_test`
with `backend/.venv/bin/python -m errata.grouping_cli --version-id
00000000-0000-0000-0000-000000000001 --page-number 1`. It returned expected exit 1
in 0.096 seconds with only the generic diagnostic; no credentials or source text
were printed. This verifies a refused connection, not a successful DB read or a
stalled established connection. Successful DB/paused-service smoke was not run.

Setup commands run successfully: `python3 -m venv .venv`, `python3 -m venv
backend/.tools`, `backend/.tools/bin/python -m pip install --no-cache-dir
uv==0.13.10`, `backend/.tools/bin/uv python install 3.12.16`, and
`backend/.tools/bin/uv sync --project backend --locked`. The four `UV_*` exports
were exactly those documented in AGENTS.md. Pip reported an available upgrade;
no upgrade was performed. No frontend dependencies, tests or builds were run in
this backend-only worker; the coordinator owns that required main-tree gate.

Author self-review checked the complete modules, membership coverage, canonical
identity inputs, overlap sweep bounds, paragraph eligibility, immutable snapshot
reads, preflight-before-fetch ordering and safe error handling. This is weaker
than independent review; no independent review is claimed. Remaining design limits
and source risks are listed above, not waived by green unit tests.

Files changed (exclusive owned paths):

- `backend/src/errata/grouping.py`
- `backend/src/errata/grouping_cli.py`
- `backend/tests/test_grouping.py`
- `backend/tests/test_grouping_cli.py`
- `docs/GROUPING_ENGINE.md`

Rulings: skill ledger scripts and reviewer dispatch were not used because they
would write outside the five owned files or violate the explicit no-helper rule.
The supplied plan and this guide are the ledger; coordinator review is still
required. No shared documentation/environment edits are needed: all local setup
used the already documented commands. No changes outside the five owned files,
no model/corpus downloads, no service changes, no pushes or PRs.

## Setup and coordinator checks

Use the exact project-local Python setup in [AGENTS.md](../AGENTS.md): root docs
venv; backend tools venv with uv 0.13.10; local Python 3.12.16 and locked backend
environment. No new dependencies or global installations are required.

Real CLI use requires `ERRATA_DATABASE_URL`, a reachable PostgreSQL instance with
the existing ingestion migrations, and an ingested immutable page/extraction run.
Ingesting that page additionally needs the existing queue, shared absolute
artifact root, API and worker settings from [ingestion setup](INGESTION_BACKEND.md).
The grouping CLI itself does not use artifacts or queue services.

Coordinator must run real DB smoke against dedicated disposable services, verify
all returned UUIDs/text against original evidence, replay identity, separate
revisions, an empty page, missing page/version, and unavailable/stalled service
with credential-safe diagnostics. Worker has no assigned services and will not
start, stop or reset any. Main-checkout full backend/frontend suites, both builds,
docs check, independent review and adversarial fixture integration remain required.

Learning exercise: trace `−5 µA` through copied spans and inferred spacing; shuffle
the input regions, then change a threshold. Explain why replay keeps derivation
identity stable, config changes replace it, and original source UUIDs stay intact.
