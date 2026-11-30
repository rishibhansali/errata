# Local foundation implementation plan

> **For agentic workers:** Use superpowers:executing-plans for your bounded task.

**Goal:** Boot a reproducible local API and UI with truthful dependency status.

**Architecture:** Retain the proposed Python modular application, independent
worker boundary and PostgreSQL evidence store. Build backend and frontend in
isolated worktrees against the status contract below. This slice is a prerequisite
to G1, not completion of G1 or a functioning question-answering engine.

**Tech Stack:** Python 3.12 compatibility spike, FastAPI/Pydantic, PostgreSQL with
pgvector, Redis-compatible queue, React/TypeScript/Vite. Lock exact compatible
versions after checking upstream metadata; defer ML weights and PDF parsers.

**Spec:** [Product specification](../../../PROJECT_SPEC.md),
[architecture](../../../ARCHITECTURE.md), [roadmap](../../../ROADMAP.md).

## Authorization and approach
The owner requested starting the existing plan, faster parallel delivery, local
development and remote PRs on November 30. Use parallel foundation tasks because
their contracts can be fixed now. Sequential implementation would delay independent
work; implementing every subsystem at once would require guessing unverified
extraction and model contracts. Retain all release gates. Product PR merges and
deployments still require authorization.

## Global constraints
- Project-local dependencies only; no globally installed runtimes or packages.
- Owner's configured Git identity only; no AI co-author trailers or bot listings.
- No vendor corpus downloads, model egress or paid services in this slice.
- No fabricated benchmarks, human review status or enabled product features.
- Pin dependency versions and document actual commands and license sources.

## Ownership
| Owner | Exclusive paths |
|---|---|
| Backend worker | `backend/`, `infra/`, `docs/FOUNDATION_BACKEND.md` |
| Frontend worker | `frontend/`, `docs/FOUNDATION_FRONTEND.md` |
| Coordinator | Root documents, `.github/`, `scripts/`, this plan, integration |

Workers must not edit other paths. Report requested shared-file changes instead.
Commit each worker's work; coordinator reviews and integrates with separate
`git merge --no-ff` commits into a descriptive PR branch in the main checkout.

## Shared interface
API on loopback port 8000, UI on loopback port 5173. UI uses same-origin `/api`
requests with Vite proxy stripping `/api` before forwarding to the API.
`GET /health/live` returns 200 `{"status":"ok"}` without contacting dependencies.
`GET /health/ready` returns 200 when dependencies are ready, otherwise 503:
`{"status":"ready|not_ready","checks":{"database":"ok|error","queue":"ok|error"}}`.
No credentials or exception details in responses. Bound dependency timeouts.

## Review focus
- Missing configuration must not fabricate successful readiness.
- A stopped service must produce bounded 503 without breaking liveness.
- Browser network failure and 503 must be visibly distinct from success.
- Installation must reproduce from committed locks, without global mutation.
- No secrets, document content or raw dependency errors in browser responses.

## Task 1: Backend and services
- [x] Check current upstream package compatibility and licenses; document selected
  runtime workflow before installing it locally. Preserve the root docs venv.
- [x] Write failing tests for liveness, readiness success/failure/timeouts and
  settings validation in `backend/tests/`.
- [x] Implement an app factory in `backend/src/errata/api/`, settings and bounded
  real database/queue probes. Produce dependency locks and backend build metadata.
- [x] Add loopback-only Compose services in `infra/`, choosing a Redis-compatible
  distribution after inspecting license terms. Add health checks and local config.
- [x] Run backend tests and package build. Boot services and API, verify real HTTP
  readiness and degraded dependency behavior; report Docker absence as a blocker.
- [x] Document exact setup/test/build/smoke commands and a dependency matrix in
  `docs/FOUNDATION_BACKEND.md`. Commit and report evidence.

## Task 2: Frontend
- [x] Select a compatible local Node workflow and pinned React/TypeScript/Vite
  dependencies; document upstream compatibility and license sources.
- [x] Write tests for readiness success, 503, unavailable server and retry.
- [x] Implement an accessible application shell in `frontend/src/` with real API
  status, useful startup instructions and honest pending ingestion/evidence areas.
  Do not add fake upload, question or answer interactions.
- [x] Build production assets and run tests; check browser rendering if available.
- [x] Document local setup/test/build in `docs/FOUNDATION_FRONTEND.md`; commit.

## Task 3: Integration and PR
- [x] Review worker diffs and resolve contract issues before per-worker merges.
- [x] Update root development commands, README status and CI from verified results.
- [x] Run documentation checks, complete backend/frontend tests and builds from
  the main checkout. Run real service/API smoke and inspect the UI.
- [x] Audit authors/trailers and tracked files, push the feature branch and open a
  PR as the owner. Keep blockers and incomplete G1 items explicit.
- [x] Remove integrated worker worktrees/branches after workers have stopped.

## Learning exercise
Run liveness and readiness requests, stop the queue service, then repeat. Explain
why a living API can be unready. Restore the queue and verify recovery.

## Next slices
Finish G1 with schema migrations, immutable uploads, durable jobs and permitted
synthetic PDF fixtures. Then parallelize extraction/retrieval and evidence UI work
against reviewed contracts, followed by G3 answer validation. G4–G6 retain their
human review and measured evaluation prerequisites regardless of calendar speed.

## Main-checkout verification — November 30, 2026

Backend: 25 tests passed with warnings as errors; wheel and source builds passed.
Frontend: 9 tests and production build passed after locked installation.
Documentation checks and diff whitespace checks passed. Real Compose smoke verified
200 readiness, independent queue/database 503 failures and recovery. The established
paused-query regression returned 503 in 2.015 seconds with live=200, then recovered
with no remaining probe sessions. Browser inspection showed Dependencies ready
through the actual frontend proxy. Both worker branches were merged independently
with merge commits, and their workers and worktrees were released/removed.
No G1 completion or question-answering capability is claimed.

Published for review: [foundation PR #1](https://github.com/rishibhansali/errata/pull/1).
PR remains unmerged. GitHub author is rishibhansali; all commits use the configured
owner identity without co-author trailers.
