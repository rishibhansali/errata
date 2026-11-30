# Retrieval preparation: evidence-preserving text and table path

Research date: November 30, 2026. Status: proposal, not implementation or a
dependency lock. No packages, model weights or corpus PDFs were downloaded;
no benchmarks or human evidence review were performed. Upstream metadata and
source text were inspected. This document does not approve corpus rights.

## Recommendation and scope

Build immutable text grouping and snapshot publication first, then exact dense
search plus BM25, RRF and a small cross-encoder. Run a separate, bounded Docling
table experiment before choosing the production table adapter. This preserves
[RET-01 and EXT-02](../PROJECT_SPEC.md), the [architecture](../ARCHITECTURE.md)
and [Week 2/G2](../ROADMAP.md). A text-only intermediate slice is useful but does
not pass G2 or constitute the text/table MVP. Keyword-only is an ablation, never
the completed hybrid retriever. Answers and numerical reasoning remain later work.

The first useful demo should accept an explicit immutable snapshot and revision
scope, return ranked passages with original character overlays, and expose all
channel scores. The table addition must retrieve a cell together with its headers,
units, conditions and footnotes; a flattened string alone is not numerical evidence.

## What the repository actually provides

- [pdf_child.py](../backend/src/errata/pdf_child.py) emits one nonblank PDFium
  character token per valid box. It discards whitespace and degenerate boxes,
  transforms native coordinates to normalized rendered-page coordinates, and
  retains source box/crop/rotation/render dimensions. These are unreviewed
  characters, not sentences, paragraphs, reading order or tables.
- [worker.py](../backend/src/errata/worker.py) derives page UUIDs from revision
  and page number, then region UUIDs from page UUID and emitted-list ordinal.
  The ordinal is not stored as a column. The page API sorts UUIDs, which is not
  reading order. Do not concatenate that API response as a passage.
- [Migration 0001](../backend/migrations/versions/0001_ingestion.py) and
  [schema](SCHEMA.md) enforce one extraction run per revision and immutable
  evidence updates. Re-extraction with changed output must not reuse these region
  identities. A later multi-run extraction schema needs a separate migration;
  this proposal only derives records from existing immutable characters.
- Existing region/page endpoints resolve immutable evidence. The API, snapshot,
  family-ID and table schemas beyond ingestion are still proposed. The current
  database stores manufacturer/family names on documents, not family UUIDs.

## Proposed grouping contract

Keep `regions` unchanged. Add append-only `grouping_runs` and `retrieval_units`,
with ordered memberships referencing existing region IDs. A grouping run is
identified by source extraction-run IDs, grouper version, configuration hash and
input-evidence hash. Never set the original region's review status automatically.

Proposed records (UUIDs unless marked otherwise):

```text
GroupingRun {
  id, extraction_run_ids[], algorithm_version, config_sha256,
  input_evidence_sha256, created_at
}
RetrievalUnit {
  id, grouping_run_id, version_id, page_id, page_number: int>=1,
  kind: text_passage|table_row, display_text: string,
  retrieval_text: string, retrieval_text_sha256,
  bbox: [x0,y0,x1,y1], members: [EvidenceSpan],
  context_unit_ids: UUID[], warnings: string[], review_record_id: UUID|null
}
EvidenceSpan {
  start: int, end: int, region_ids: UUID[],
  operation: copied|inserted_space|inserted_newline|normalized
}
ReviewRecord {
  id, subject_id, subject_sha256, status: proposed|approved|rejected,
  reviewer, reviewed_at, notes, supersedes_review_id: UUID|null
}
```

Offsets are half-open Unicode code-point offsets into `retrieval_text`, not UTF-8
bytes. Every noninserted span must map to source characters; inserted separators
have no region IDs and are explicitly inferred. Retain display text and all
normalization operations. Source glyphs may map many-to-many for ligatures; never
drop a minus sign, micro prefix, comparator or superscript silently. Review records
are append-only; a snapshot pins specific review IDs rather than consulting a
mutable “latest approved” value.

Propose geometry-based line grouping within a page and detected column, then
paragraph grouping with explicit gap thresholds relative to median glyph height.
Store ordered IDs, line boxes and all thresholds. Do not join across columns,
pages, ambiguous overlaps or table-like layouts. Mark ambiguous groups for review;
an inferred space is not a recovered original whitespace character. Start with
horizontal born-digital prose; vertical text and unresolved reading order are
unsupported. Rebuilding the same inputs must produce the same ordering and IDs
(UUIDv5 over run identity and canonical unit content); changed grouping produces
new units without changing any character citation.

Bound passages by the selected tokenizer: propose at most 240 wordpieces including
special tokens, overlap at complete line boundaries only. Preserve overlap
membership so evaluation can deduplicate evidence. Do not split a table's required
header/footnote set to fit this limit: create a bounded row view with explicit
context or mark it too large. Chunk limits are proposals to freeze before dev runs.

## Immutable snapshot contract

Extend the planned `corpus_snapshots` and `snapshot_versions` design; use a UUID
API ID plus unique SHA-256 of canonical UTF-8 JSON (sorted keys, fixed numeric
serialization, no nonfinite values). The manifest excludes its own digest:

```text
ManifestV1 {
  schema_version: 1, scope_id, created_at,
  versions: [{version_id, document_id, source_sha256, extraction_run_id,
              parser_version, parser_config_sha256, rights_record_sha256}],
  grouping_runs: [{id, algorithm_version, config_sha256}],
  units: [{unit_id, content_sha256, review_record_id}],
  models: [{role, repository, revision, file_sha256s,
            tokenizer_sha256, max_tokens, dimension, normalization, license_url}],
  dense: {model_revision, dimension: 384, metric: cosine,
          row_count, ordered_unit_ids_sha256, rows_sha256},
  bm25: {artifact_sha256, ordered_unit_ids_sha256, tokenizer_version,
         tokenizer_config_sha256, algorithm, k1, b, epsilon, statistics_scope},
  retrieval: {channel_k: 30, rrf_k: 60, rerank_k: 10, config_sha256},
  enabled_modalities: string[], limitations: string[],
  code_git_sha, dependency_lock_sha256
}
```

`units` and model file digests may be immutable sidecar manifests whose hashes
are included above. Dense rows and BM25 must contain exactly the same eligible
unit IDs, with hashes covering text, membership and frozen review state. Source
rights metadata remains distinct from extraction correctness review.

Build outside the query-visible snapshot: stage content-addressed artifacts and
dense rows, validate counts/hashes/FKs/model dimensions, then publish the manifest
and snapshot membership in one DB transaction. No model calls inside that
transaction. Queries bind the published ID once; a later publication cannot
change an in-flight query. Unpublished/mismatched artifacts fail closed, with no
fallback to a different snapshot. Do not persist Python pickle objects for BM25;
store validated JSON/token-frequency artifacts and reconstruct the scorer.

Deletion/tombstone policy is a prerequisite to offering deletion: retained IDs
must become unavailable, never point to replacement evidence; invalidate snapshot
availability and caches explicitly. No deletion workflow is implemented here.

## Retrieval and API contracts

Proposed internal interfaces:

```text
group(extraction_run_ids, config) -> GroupingRun + RetrievalUnit[]
build_snapshot(version_ids, grouping_run_ids, model_config) -> unpublished UUID
publish_snapshot(snapshot_id) -> manifest_sha256
search(question, snapshot_id, resolved_scope, mode) -> RetrievalResult
rank(question, candidates, pinned_model) -> ScoredUnit[]
```

Resolve scope once as the intersection of snapshot membership, allowed scope and
explicit filters. Do not silently substitute newer revisions. Both channels get
the same eligible IDs before top-K selection. Implement family UUID resolution
before accepting `family_ids`; do not pretend current family-name strings are UUIDs.

For a retrieval-only demo, propose a new `POST /v1/retrieval/search`, distinct from
the planned answer-producing `POST /v1/queries` in [API.md](API.md):

```text
Request {
  question: string[1..4000], snapshot_id: UUID,
  filters: {family_ids: UUID[], version_ids: UUID[]},
  mode: hybrid|dense_only|bm25_only = hybrid
}
RetrievalResult {
  snapshot_id, manifest_sha256, resolved_scope_sha256, config_sha256,
  mode, status: complete|no_candidates,
  hits: [{unit_id, version_id, source_sha256, page_number, bbox,
          text, evidence_region_ids: UUID[], context_unit_ids: UUID[],
          review_record_id, warnings,
          scores: {dense_cosine: number|null, bm25: number|null,
                   rrf: number|null, cross_encoder_logit: number|null},
          ranks: {dense: int|null, bm25: int|null, fused: int|null}}],
  timing_ms, trace_id
}
```

This returns evidence candidates, no claims, numerical answers or confidence
probabilities. Unknown IDs are 404, unpublished/inconsistent snapshot 409,
malformed scope 400, invalid schema 422, dependency failure 503 and timeout 504.
Use the existing error envelope. Empty scope returns no candidates; failed models
are errors, not a silently successful keyword-only run. Public callers cannot
choose arbitrary model paths or expand budgets. Keep question/content out of
default logs. Whether this endpoint should remain owner-only is an open decision.

**Dense:** use `vector(384)` rows keyed by `(snapshot_id, unit_id)` with frozen model
identity. Normalize embeddings, reject zero/nonfinite/wrong-size vectors. Exact
search means filtered `ORDER BY embedding <=> :query_vector, unit_id LIMIT 30`,
not an HNSW/IVFFlat index. Add ordinary membership indexes; do not introduce ANN
until measured need. pgvector supports exact search by default and cosine distance
via `<=>`; its license is PostgreSQL License. [Upstream](https://github.com/pgvector/pgvector)

**BM25:** propose `rank-bm25==0.2.2`, `BM25Okapi(k1=1.5,b=0.75,epsilon=0.25)`.
Freeze snapshot-wide IDF/length statistics; scope filters restrict candidate IDs,
not recompute statistics per request. Preserve engineering identifiers, decimal
points, signs, micro symbols and unit tokens with a versioned tokenizer. No
stemming initially. Score only eligible IDs, then top 30; exclude entries with
no query-token overlap even if all scores tie. Empty/tokenless corpora need an
explicit empty path. Upstream supplies no automatic preprocessing, depends on
NumPy and uses Apache-2.0; its batch scorer accepts selected document indexes.
[Source](https://github.com/dorianbrown/rank_bm25)

**Fusion/rerank:** deduplicate by unit ID, sum `1/(60+rank)` using one-based channel
ranks, missing channel contributes zero. Break ties by stable unit ID. Rerank the
at-most-60 union and retain top 10, then bounded context expansion. Preserve
pre/post ranks to quantify candidate loss. Query plus passage must fit 512 tokens;
propose rejecting a query above 128 wordpieces with 422 rather than silently
truncating constraints. Use raw reranker logits as scores, never probabilities of
truth. Defaults follow architecture, not empirical tuning. Ablation modes must
explicitly record whether reranking was applied in the frozen run config.

## Upstream compatibility and licensing evidence

Checked primary metadata on the research date. Python/package declarations and
wheel availability establish a plausible compatibility path, not an executed
resolver, import or inference test. Current upstream versions are observations,
not approved lockfile changes; never install unbounded `latest` from this table.

| Component | Evidence and implications |
|---|---|
| Sentence Transformers | [PyPI metadata](https://pypi.org/pypi/sentence-transformers/json) reported 6.3.0, Python >=3.10, torch >=2.2 and transformers >=5,<6. Python 3.12 fits the declaration. Code [Apache-2.0](https://github.com/huggingface/sentence-transformers/blob/main/LICENSE). Transitive versions still need resolution and license inventory. |
| PyTorch | [PyPI metadata](https://pypi.org/pypi/torch/json) reported 2.15.0, Python >=3.11, and `torch-2.15.0-cp312-cp312-macosx_14_0_arm64.whl`. This is evidence for Python 3.12 on Apple Silicon/macOS >=14; explicitly select CPU. [License](https://github.com/pytorch/pytorch/blob/main/LICENSE) has BSD-style redistribution conditions and third-party notices. No Intel wheel was listed for that release. |
| Intel Macs | Do not promise current-stack support. [Docling installation](https://docling-project.github.io/docling/getting_started/installation/) documents a legacy PyTorch 2.2.2 path with Python <=3.12. That does not establish compatibility with every current transitive dependency; select/test a separate lock or restrict support to arm64. |
| BM25 | [0.2.2 metadata](https://pypi.org/pypi/rank-bm25/0.2.2/json) has no Python constraint and depends on NumPy. Pure Python code is plausible on 3.12/macOS CPU; a compatible NumPy wheel and actual import still need checking in the implementation spike. |
| Docling | [Metadata](https://pypi.org/pypi/docling/json) reported 2.155.0, Python >=3.10,<4, delegating to `docling-slim[standard]==2.155.0`. Python 3.12 fits, but the full dependency graph has not been resolved here. Code [MIT](https://github.com/docling-project/docling/blob/main/LICENSE); model terms are separate. |

Proposed small checkpoints, resolved through Hugging Face model metadata and
checked via revision-specific configuration files (no weights fetched):

| Role | Immutable proposal | Properties and limits |
|---|---|---|
| Embedding | `sentence-transformers/all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` | 384 dimensions, approximately 22.7M parameters, English; model card declares Apache-2.0. [Pinned card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/README.md); [configuration](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/sentence_bert_config.json) limits sequences to 256. General passage baseline, not validated technical retrieval. |
| Reranker | `cross-encoder/ms-marco-MiniLM-L6-v2` at `233902d25c440f23af6f7d6e94d2946bac0bee0a` | Approximately 22.7M parameters, English, Apache-2.0 model-card declaration. [Pinned card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/blob/233902d25c440f23af6f7d6e94d2946bac0bee0a/README.md); [configuration](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/blob/233902d25c440f23af6f7d6e94d2946bac0bee0a/config.json) specifies six layers, 512 positions and identity score activation. Published throughput is V100 GPU data, not local CPU evidence. |

At implementation, freeze tokenizer/config/weight file hashes as well as repository
revision, prefer safetensors, disable remote code and runtime downloads, and verify
license files/notices for the selected artifacts and dependencies. Model-card
licensing is publisher metadata, not approval of the PDF corpus or training data.

**Estimates only:** 22.7M float32 parameters imply roughly 91 MB of raw parameters
per model, approximately 182 MB combined. This excludes buffers, activations,
tokenizers and framework memory. Budget an initial 1–3 GiB process envelope and
2–4 GB local dependency/cache allowance, then measure; these are not guarantees.
For a hypothetical 10,000 passages, raw 384-dimensional float32 vectors use
15.36 MB before DB overhead. BM25 dictionaries and character memberships can
dominate that storage. Start one model-owning worker, CPU batches of 8 and bounded
threads; loading models per API process multiplies memory. No CPU latency or
recall estimate is defensible yet; the existing 15-second target is unmeasured.

## Docling versus incremental grouping

Incremental grouping reuses existing parser/render infrastructure and introduces
no extraction model. It is easier to trace and test but cannot infer reliable table
structure or recover discarded whitespace perfectly. Do not stretch a line grouper
into an unreviewed table parser.

Docling offers layout/table extraction and configurable table structure/cell
matching, offline model paths, CPU execution and resource options.
[Advanced options](https://docling-project.github.io/docling/usage/advanced_options/)
Its adoption adds model artifact storage, transitive native dependencies, conversion
timeouts and a second coordinate system to reconcile with current evidence. Use
PDF-only input, OCR disabled initially for born-digital pages, explicit CPU and
local artifacts, no remote services/plugins or automatic model downloads. Keep it
in a separate adapter/experiment; existing parser budgets are not validated for it.

The [Docling model repository](https://huggingface.co/docling-project/docling-models)
declares CDLA-Permissive-2.0 and Apache-2.0, distinct from MIT code. Metadata resolved
to `2199320848bb9a8a519d22e4b528185a4f9a6f64`; this is a research reference,
not a complete selected pipeline. Layout and optional OCR models require their own
repository revisions, file hashes and term checks. Do not assume one MIT license
covers the pipeline. Full artifact selection and download/RAM costs remain open.

Propose the following experiment output alongside, never overwriting, G1 evidence:

```text
TableProposal {
  id, adapter_run_id, version_id, page_id, table_bbox,
  cells: [{id, row_index, col_index, row_span, col_span, raw_text, bbox,
           evidence_region_ids, header_cell_ids, footnote_region_ids,
           raw_unit, conditions_text, role: min|typ|max|unknown}],
  unresolved_mappings, review_record_id
}
```

Indices are zero-based, spans positive, boxes use existing normalized top-left
rendered coordinates. Preserve native Docling coordinates and conversion metadata.
Match cells to original character boxes with explicit ambiguity reporting; an
overlap match alone does not prove cell membership. OCR-only/missing characters
cannot be assigned fabricated G1 IDs; leave unresolved and block numeric promotion.
Only reviewed mappings can produce typed facts. A row retrieval view includes all
required header, condition, unit and footnote references, not just the matched value.

## Dependency order, tests and human gates

1. Agree on grouping, review and snapshot contracts; add deterministic owned
   fixtures for columns, rotation/crop, spaces, ligatures, hyphens, units and tables.
   Verify unchanged character UUIDs and API resolution before/after grouping.
2. Implement append-only grouping and review records, then immutable snapshot
   manifests/publication. Test replay determinism, changed-config identity,
   invalid references, checksum mismatch, partial-build crashes and concurrent
   publication. A query bound to snapshot A must never see B's rows.
3. In an authorized local Python 3.12 environment, lock the optional retrieval
   dependencies and model artifacts. Run a real CPU load/embedding/reranker smoke
   on owned text; record architecture/OS, versions, output dimensions and memory.
   A fake embedder unit test does not establish compatibility.
4. Implement exact dense and BM25 on identical filtered IDs. Test exact distances
   against hand-computed vectors, filtered-top-K traps, empty corpora, ubiquitous
   terms, identifier tokenization, nonfinite vectors and stable ties. Test RRF
   with hand-ranked lists and provenance through deduplication/context expansion.
5. Add cross-encoder and retrieval-only API; test token-budget rejection, deadline,
   unavailable model, revision scope and stage scores. Real pgvector smoke must
   prove publication and search with the configured service. Run main-checkout
   documentation checks, both full suites and both builds after integration;
   browser-check any eventual evidence UI changes.
6. Compare extraction on 20 representative, rights-approved pages, including at
   least 10 tables. Review merged cells, header hierarchies, units, min/typ/max,
   footnotes, rotation and multi-column order against original rendered pages.
   Record errors, corrections and review identity; Docling confidence is not review.
7. Freeze 20 genuinely reviewed dev questions for G2; measure dense-only,
   BM25-only, fused and reranked candidates on identical snapshots/filters.
   Follow [EVALUATION.md](../EVALUATION.md): Recall@5/10/20, MRR@10, page/region
   deduplication, required evidence-set coverage and raw ranks before/after
   reranking. Record at least three timed repetitions, failures and cold/warm
   policy. No test-set tuning and no superiority claim from synthetic fixtures.

Minimum human work before G2 is the 20-page/10-table inspection and 20 approved
dev questions, with every numeric input verified against headers and conditions.
Rights review must precede corpus acquisition/use; neither rights nor correctness
review has occurred in this research task. A second reviewer or disclosed delayed
blind owner pass follows the evaluation agreement. The eventual 100-question
release target remains unchanged.

Learning exercise: take one owned synthetic sentence, trace its character IDs into
one grouped unit and both index records, then manually compute its two-channel
RRF score. Change the grouping configuration and explain why character citations
stay stable while the grouping and snapshot identities change.

## Unanswered decisions and validation record

- Confirm target Mac architecture/OS and choose an exact dependency lock after
  resolver/import testing; current metadata alone does not certify the stack.
- Approve the proposed model pair versus another retrieval-trained checkpoint
  after dev evidence; choose resource/thread limits from actual local measurements.
- Select rights-approved pages and the reviewer, and decide which tables are
  supported after the separate extraction comparison.
- Decide the family-ID migration, retrieval-only API exposure, grouping thresholds,
  long-query policy and review-event schema before implementing those contracts.
- Select the complete Docling layout/table artifact set and its licenses before
  adoption; resolve multi-run extraction identity before reparsing old revisions.
- Define snapshot tombstoning/retention before deletion is offered.

Research commands: `python3 -m venv .venv` succeeded; repository reads and primary
web browsing were read-only. Python urllib metadata fetching failed on the local
certificate trust store; `curl -fsSL` fetched the same metadata with TLS verification
enabled, without changing certificates or installing anything. One guessed table
example URL was unavailable; the official advanced-options page supplied the
table configuration reference instead. No root environment documentation was
edited because this task owns only this document.

Validation command: `.venv/bin/python scripts/check_docs.py`. This is a documentation
check, not application tests. Application suites/builds and real service/model
smokes are deliberately deferred to implementation and main-checkout integration:
application dependency installation, model downloads and feature changes were
outside this task. New user setup steps for this research document: **none**.
