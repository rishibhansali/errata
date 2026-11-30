# Ingestion frontend

Task 2 implements the upload, job status and immutable page evidence UI. It preserves
the foundation health display. No answer generation or retrieval is available.
Live ingestion integration is pending coordinator verification with Task 1; the
browser fixture described below is not evidence of backend correctness or G1 acceptance.

## Reproduce

Use the exact project-local Node archive download, SHA-256 verification and extraction
workflow in [the frontend foundation guide](FOUNDATION_FRONTEND.md). This worker
recreated the documentation venv first with `python3 -m venv .venv`, downloaded
Node 24.22.3, verified the archive against official SHASUMS256.txt, and ran `npm ci`.
No dependencies were added or installed globally; the existing lockfile is unchanged.

From the repository root, after that runtime setup:

```sh
.venv/bin/python scripts/check_docs.py
export PATH="$PWD/frontend/.runtime/node-v24.22.3-darwin-arm64/bin:$PATH"
cd frontend
npm ci
npm test
npm run build
npm run dev -- --port 5179
```

Port 5179 avoids the running foundation frontend on 5173. The normal Vite proxy still
uses the real API at `127.0.0.1:8000`, stripping `/api`; do not submit test uploads
to a shared demo. Production hosting must provide that same-origin reverse proxy.
For isolated visual checks with **simulated services only**, run this instead:

```sh
export PATH="$PWD/frontend/.runtime/node-v24.22.3-darwin-arm64/bin:$PATH"
cd frontend
node visual-fixture.mjs
```

Open `http://127.0.0.1:5178`. This uses an isolated fixture API on 8178 and an obvious
fixture banner; it never uses the foundation API or database. The page is synthetic
SVG test artwork, not a parsed PDF or a human-reviewed extraction. Ctrl-C stops both
fixture servers. Neither fixture is imported into the production application.

## Interaction and code path

- Expand **Add a PDF**. Enter manufacturer, family, publisher document ID, title,
  kind, revision, source URL, terms URL, human reviewer and permitted local uses.
  Publication date is optional. Approval starts unchecked and reviewer starts blank.
  Explicit confirmation records `approved_local`; public access never implies rights.
  `retrieved_at` records the UTC upload-attempt timestamp. Source/terms URLs are
  provenance strings; the frontend does not fetch them.
- The browser checks required fields, HTTP(S) URLs and the 25,000,000-byte limit.
  PDF structure, encryption, page count and authoritative metadata bounds remain
  server checks. Selected file and metadata remain in memory, not browser storage.
- `src/ingestion-api.ts` sends multipart `file` and JSON `metadata`, with one UUID
  idempotency key per attempt. Temporary errors offer **Retry same upload**, keeping
  the file, exact metadata timestamp and key. Editing an input starts a new attempt.
  Successful uploads lock that attempt; **Start another upload** requires fresh
  confirmation. Closing/reloading the browser loses the in-memory retry key; content
  deduplication on the backend remains authoritative.
- Errors 409/413/415/422/503 have safe, actionable messages; network/proxy failures
  allow recovery. Raw error bodies and exception internals are never displayed.
  A receipt must contain document, version and job identity before acceptance.
- `src/Ingestion.tsx` loads paginated documents and the selected document's versions
  endpoint. Revision selection is by immutable ID, never by date or “latest.” The
  full revision ID and SHA-256 remain visible next to its evidence.
- Job polling waits two seconds after each response, never overlaps automatic
  requests, stops on terminal state or transport error, and pauses after 150 checks.
  Requests have a 15-second deadline; navigation/unmount aborts obsolete requests.
  **Refresh job status** resumes checks. **Retry processing** appears only for a
  failed retryable job; the server enforces attempts and returns conflicts safely.
- Page navigation is one-based and resets when the revision changes. A missing
  page is an explicit recoverable state, not fabricated evidence. Terminal job
  success/review state refreshes the page. Image failure offers **Refresh page**.
- Region rectangles use normalized top-left coordinates directly, without applying
  page rotation twice. Percentage overlays share the image's responsive container
  and appear only after image load. Both overlays and text-region controls are
  native buttons: Tab, then Enter/Space selects them with `aria-pressed`. Extracted
  text is rendered as text, never HTML. Unreviewed status remains visible.

## Verification and execution ledger

Task 2 complete locally; combined-checkout integration is pending.

- Initial contract/UI suites failed because implementation modules were absent;
  implementation then passed. A later versions-endpoint regression failed before
  the selector was changed to fetch the complete revision list. A malformed-success
  receipt regression failed before response validation was added.
- `npm ci`: passed, 99 packages, zero audit vulnerabilities at this run. The existing
  optional fsevents install-script warning remained; no script approval was added.
- `npm test`: 30 tests passed, including the nine preserved readiness tests,
  explicit rights/reviewer and metadata validation, 200/202 upload contracts,
  identical retry key/body, safe error statuses, terminal/error/bounded polling,
  unmount cleanup, conditional processing retry, revision/page reset, image-load
  overlay gating, coordinate mapping, and API-relative image restrictions.
- `npm run build`: passed TypeScript and Vite; no new dependencies.
- `.venv/bin/python scripts/check_docs.py`: passed after adding this guide.
- `git diff --check`: passed.
- Orca desktop and 390px mobile screenshots inspected against the labeled fixture.
  Expanded form and evidence fit at mobile width; measured scrollWidth = innerWidth
  = 390. Keyboard Enter selected the region and both controls reported pressed state.
  Mobile image width was 308px; the 80%-wide overlay measured 246.39px (rounding).
  Next page showed page 2 and disabled the end-of-document button. Browser console
  contained no runtime errors in the inspected session.

Ruling: use this owned guide as the task ledger; do not edit shared plan/root files.
Ruling: self-review without helpers under the dispatch constraint; independent
coordinator review remains required. No push or PR was made by this worker.
Ruling: avoid heavy rendering dependencies; the API supplies the image and corrected
coordinates. This requires backend rotation/crop correctness to be checked live.
Ruling: file-input submission in the component test uses a submit event because
jsdom's required-file validity does not recognize user-event's populated FileList;
real browser controls retain native validation. No production workaround was added.

## All setup requirements and remaining integration work

Frontend tests/build need only the local Node/npm runtime and `npm ci`; no frontend
environment variables, API keys, model providers or cloud services are needed.
Documentation checks require the root venv. Real operation additionally requires:

1. The locked backend runtime/dependencies from [backend setup](FOUNDATION_BACKEND.md).
2. Docker Desktop running and reachable PostgreSQL/pgvector plus Valkey; use isolated
   project/ports/volumes for acceptance tests, preserving the foundation demo.
3. Backend `ERRATA_DATABASE_URL`, `ERRATA_QUEUE_URL` and
   `ERRATA_PROBE_TIMEOUT_SECONDS` from the backend environment example, matching
   the selected services and credentials. Compose requires `POSTGRES_USER`,
   `POSTGRES_PASSWORD` and `POSTGRES_DB`; keep local credentials out of Git.
4. Task 1 ingestion migrations, a writable local artifact store, the API and the
   separate ingestion worker, with all Task 1-specific settings documented by its
   owner. Those settings are not present in this branch and cannot be verified here.
5. The `/api` reverse proxy to that API. Isolated integration needs its own proxy
   target; the normal Vite config retains port 8000 and has no new environment option.
6. An approved local PDF plus actual human reviewer/rights metadata. No vendor
   documents, human reviews, benchmark labels or accuracy results were created here.

Coordinator: merge backend and frontend, run both full suites/builds in main, verify
real upload/duplicate/two-revision flow, crash/retry recovery, and rotated/cropped
PDF overlays. Backend tests/build and real ingestion smoke were not run by this
frontend-only worker. Proposed shared changes: link this guide from root setup,
update API/UI implementation status after live verification, and document an
isolated frontend proxy target alongside backend smoke commands. No shared endpoint
or metadata changes are requested.

Learning exercise: select revision A, note its ID/hash and page 2, then select B.
Explain why page navigation resets and why a revision label alone is insufficient
to identify cited evidence. In the network inspector, compare a failed upload and
its retry: the key and complete metadata JSON should be identical.

## Independent review follow-up

The two P2 findings were reproduced before fixes: the cursor retry regression
failed to load the second page, and four malformed-response UI regressions failed
to show recoverable errors (object values also caused React child errors).

The document list now increments a separate request-attempt counter when **Load
more documents** is clicked. Retrying an identical cursor runs the request again
and preserves already loaded pages; it does not reset the selected revision.

Successful responses pass complete consumed-shape validation before state updates:
document fields and nested versions, UUID IDs, revision hashes, job status enum,
stage/error strings, retryable boolean, bounded finite progress, cursor, page counts,
finite positive dimensions, quarter-turn rotation, API-relative image paths and
region text/IDs/coordinates/review-state strings. The contract does not enumerate
region kinds/review-state strings, so those remain nonempty strings rather than an
invented enum. Invalid payloads produce the existing recoverable API-response UI;
malformed JSON is also classified as an invalid response rather than a network outage.
No schema dependency or endpoint change was added.

Additional regressions verify that switching revisions aborts both old job and page
requests and ignores delayed responses even if a mocked transport disregards abort;
image failure hides overlays until a refreshed image loads; and the request deadline
aborts at 15 seconds and cleans up timers after completion. The initial deadline
test failed because native `AbortSignal.timeout` is not driven by Vitest fake timers;
an explicit abort-controller timer preserves the deadline and permits deterministic
verification and cleanup. This was not evidence that native browser timeouts failed.

Verification from this worktree: `npm test` passed **82 tests**;
`npm run build` passed TypeScript/Vite; `.venv/bin/python scripts/check_docs.py`
passed **16 Markdown files**; `git diff --check` passed. Test fixtures now use
contract-valid UUIDs. No layout, dependencies, service configuration or setup
requirements changed; no new browser or live backend integration claim is made.
Independent coordinator review and combined-checkout verification remain required.

## Metadata contract alignment

Compared the frontend with the backend `Metadata` model via
`git show rishibhansali/ingestion-backend:backend/src/errata/api/ingestion.py`.
The seven required text inputs now use `maxlength=500`, and validation applies
the 1–500 character bound after trimming. Source and terms inputs use
`maxlength=2048`; validation checks trimmed and normalized URL length and rejects
nonempty username/password components, including encoded usernames. Credentials
are never included in the validation message. The backend remains authoritative.

Boundary regressions failed before the change and now cover each text field at
1/499/500/501 characters, whitespace-only input, both URLs at 2047/2048/2049
characters, credential variants, and form attributes. `npm test` passed **96 tests**,
`npm run build` passed, documentation checks passed, and `git diff --check` passed.
No backend files, dependencies, endpoints or setup requirements changed.
