<div align="center">

# Errata

### Technical answers. Traceable evidence.

A planned multimodal technical intelligence engine for datasheets, manuals and errata.

**Local PDF ingestion implemented · Retrieval and answers pending · No benchmark results**

[Product specification](PROJECT_SPEC.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [Evaluation](EVALUATION.md)

</div>

---

## Why Errata?

A specification may live in a table, depend on a temperature curve, or be qualified
by an erratum published later. Retrieving a paragraph is often only the first step.

Errata is designed to connect **document revisions, page regions, structured facts
and deterministic calculations** so every answer can be inspected. When the evidence
is missing or contradictory, the intended behavior is to say so.

> Illustrative workflow: “At this supply voltage and temperature, what value applies,
> and does the erratum change it?” Errata should show the relevant table or curve,
> the applicable revision, any calculation and the supporting image regions.
>
> This describes planned behavior, not an available demonstration.

## What will make it useful

| Evidence | Planned behavior |
|---|---|
| Text | Find exact technical terms and semantically related passages |
| Tables | Keep numbers connected to headers, units, conditions and footnotes |
| Graphs | Digitize a bounded class of reviewed curves and report uncertainty |
| Figures and diagrams | Retrieve and cite exact regions; richer interpretation comes later |
| Related documents | Follow explicit applicability and revision relationships |
| Missing or conflicting evidence | Abstain or show ambiguity with reasons |

```mermaid
flowchart LR
    D[Datasheets and manuals] --> I[Versioned ingestion]
    E[Errata] --> I
    I --> R[Text tables and visual regions]
    R --> H[Hybrid retrieval and reranking]
    H --> C[Conditions revisions and calculations]
    C --> A[Answer or abstention]
    A --> V[Exact page and region evidence]
```

## Project status

The local application supports validated PDF uploads, immutable revisions,
idempotent retries, durable leased processing, rendered pages and text-character
overlays. The React workspace shows actual service/job status and lets you inspect
revision IDs, hashes and unreviewed evidence. PostgreSQL/pgvector and Valkey run
locally; dependencies and runtimes are locked.

This is a G1 candidate verified with original synthetic PDFs, not a completed MVP.
There is no paragraph/table extraction, retrieval, question answering, downloaded
manufacturer corpus or reviewed evaluation dataset. Processing finishes as
`needs_review`; it never grants human review automatically.

Implementation is authorized and proceeds in parallel through reviewable PRs.
The original six-week schedule estimates effort, not mandatory delays: each phase
advances when its acceptance checks pass. Assisted graph digitization,
revision reasoning and visual retrieval are staged behind measurable gates; the
full research release may extend beyond six weeks.

## Read the plan

| Document | Contents |
|---|---|
| [PROJECT_SPEC.md](PROJECT_SPEC.md) | PRD, SRS, requirement IDs, MVP/stretch scope and acceptance expectations |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System/data-flow diagrams, alternatives, stack decisions and planned modules |
| [ROADMAP.md](ROADMAP.md) | Delivery milestones, learning time, scope gates and phase acceptance |
| [EVALUATION.md](EVALUATION.md) | 100-question review plan, three benchmark arms, metrics, judge and CI strategy |
| [Database schema](docs/SCHEMA.md) | Entities, relationships, spatial conventions, indexes and migrations |
| [API specification](docs/API.md) | Proposed endpoints, request/response contracts and error semantics |
| [Deployment and costs](docs/DEPLOYMENT.md) | Local-to-AWS strategy, budget assumptions and complete setup checklist |
| [Threat model](docs/SECURITY.md) | Trust boundaries, risks, controls and verification |
| [Learning plan](docs/LEARNING.md) | Code walkthrough agreement, exercises and vector-database learning sequence |
| [AGENTS.md](AGENTS.md) | Environment commands, contribution rules and verification requirements |

## Proposed technology

**Backend:** Python, FastAPI, Pydantic, PostgreSQL + pgvector, BM25 and Redis workers.
**Evidence processing:** Docling, a license-reviewed PDF renderer, OpenCV and typed units.
**Models:** Hugging Face/PyTorch text embeddings and cross-encoder; SigLIP/ColPali
experiments behind interchangeable adapters.
**Interface and operations:** React, TypeScript, Docker, Pytest, GitHub Actions and
OpenTelemetry; AWS after local validation.

These are reasoned proposals, not a dependency shopping list. LangChain is optional;
no orchestrator is needed unless it demonstrably simplifies the code. Model versions,
licenses, memory requirements and extraction quality must be checked before adoption.
See the [decision matrix](ARCHITECTURE.md).

## Evaluation, without invented scores

The planned dataset has at least **100 manually reviewed questions** across text,
tables, numerical graphs, cross-document questions, conflicting versions and
unanswerable cases. Current reviewed count: **0**.

Compare a strong text-only baseline, a caption-based multimodal baseline and the
complete Errata pipeline on the same frozen sources. Report retrieval quality,
numerical/unit accuracy, citation support, faithfulness, abstention, latency and
cost—with raw runs and limitations. A partial pipeline will be labeled as partial.

## Run locally

Follow [backend setup](docs/FOUNDATION_BACKEND.md) and
[frontend setup](docs/FOUNDATION_FRONTEND.md) for the exact verified commands.
Both use project-local runtimes and locked dependencies. Requirements are Python
for bootstrapping, network access for initial downloads, Docker with Compose running,
and free loopback ports 5432, 6379, 8000 and 5173. No provider keys or cloud account
are needed. Copy the backend and infra environment examples once and keep their
database credentials consistent; the frontend needs no environment variables.

For ingestion, also follow [migration, worker and artifact setup](docs/INGESTION_BACKEND.md)
and [upload/evidence UI](docs/INGESTION_FRONTEND.md). Apply Alembic migrations and
run the separate worker with the API's same database URL and absolute local artifact
root. Two process-shared slots bound upload/render work. The current implementation
requires POSIX file locks and `/bin/ps` (verified on macOS; Linux runs in CI).
Use a PDF you have permission to process and supply its provenance and rights
metadata. No credentials or approval are prefilled in the upload form.

Acceptance tests use a separate **disposable** database on 55432/56379 and API on
58000. They reset test ingestion tables and pause services; never point those tests
at your ordinary document store. Setup, rollback and all settings are in the guides.

Start Compose, the API on port 8000, then the UI on port 5173. Open
http://127.0.0.1:5173. The guides include complete test/build commands, service
stop/recovery smoke and a small readiness-versus-liveness learning exercise.

To check just the documentation:

```bash
git clone https://github.com/rishibhansali/errata.git
cd errata
python3 -m venv .venv
.venv/bin/python scripts/check_docs.py
```

The checker uses Python's standard library and needs no installed packages. The
setup environment was verified with Python 3.14.0; the backend uses Python 3.12.16
and the frontend uses Node 24.22.3. This command checks required
planning files, local file links and closed code fences; it does not test an app,
validate external URLs or render Mermaid diagrams.

No cloud account, provider key or paid service is needed to read or validate the plan.
`.env.example` documents proposed settings; no application consumes them yet.

## Learn while building

This is Rishi Bhansali's personal engineering and learning project. Implementation
sessions will explain the concept, walk through the code, demonstrate tests and
leave a small hands-on exercise. Vector databases, retrieval tradeoffs, numerical
reasoning and deployment will each be taught through the project's own code.

The [learning plan](docs/LEARNING.md) makes that agreement explicit. Start with the
service-stop exercise in the setup guides; schema, upload and ingestion come next.

## Source rights and project license

Project-authored code and documentation are [MIT licensed](LICENSE). That license
does not apply to third-party datasheets, manuals, model weights or dependencies.
Public accessibility does not establish redistribution rights. The initial corpus
will use a source/rights manifest; vendor PDFs and derived crops stay outside Git
unless redistribution is explicitly permitted.

**Owner and maintainer:** [Rishi Bhansali](https://github.com/rishibhansali).
