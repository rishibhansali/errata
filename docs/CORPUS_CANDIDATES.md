# Manufacturer corpus candidates

Status: candidate research, checked **2026-11-30**; not a reviewed dataset.
Eight document identities are proposed across two microcontroller families.
No vendor PDFs were downloaded, ingested, rendered or hashed; no model weights
were obtained. There are no newly reviewed labels or benchmark results.
Web catalog/HTML observations and search-index descriptions below are discovery
evidence, not verification of the bytes a future PDF download would return.

This prepares the text/table slice in [ROADMAP.md](../ROADMAP.md), under the
corpus and graph contracts in [PROJECT_SPEC.md](../PROJECT_SPEC.md), the immutable
evidence path in [ARCHITECTURE.md](../ARCHITECTURE.md), and the review/split rules
in [EVALUATION.md](../EVALUATION.md). It changes no application behavior.

## Selection and evidence conventions

**Proposal:** retain the STM32F405/415 lead and add TI's MSP430FR599x/596x
family, initially restricted to MSP430FR5994. TI's
[product catalog](https://www.ti.com/product/MSP430FR5994) explicitly connects
its datasheet, device errata and family user guide. Its
[HTML datasheet](https://www.ti.com/document-viewer/MSP430FR5994/datasheet)
lists active/low-power current characteristics, ADC specifications and I/O
diagrams. This provides a traceable second relationship set and table/graph
discovery leads without needing a PDF download. It does not establish that any
graph satisfies the project's supported-curve contract.

The tradeoff is two MCU families rather than a wider component mix. Their shared
electrical-specification vocabulary helps bounded table experiments, but cannot
support claims of generalization to all component types. Large reference manuals
also require strict page sampling to keep review manageable.

Throughout this document:

- **Catalog date/version** means the upstream listing's update metadata, not a
  verified PDF publication date or immutable revision identity.
- **Document date/revision** means an explicitly observed HTML header or indexed
  publisher-document description. Search-index observations can be stale.
- **Unknown** is intentional. It must not be filled from a filename, search
  engine publication timestamp, presumed revision sequence or current date.
- Titles in the table are shortened descriptive labels; the linked upstream
  catalog supplies the full title. PDF links are recorded pointers, not claims
  of successful acquisition. HTML and PDF pagination must later be reconciled.

## Eight candidates

ST rows use the [STM32F405/415 catalog](https://www.st.com/en/microcontrollers-microprocessors/stm32f405-415/documentation.html)
and its indexed version/date listing. The
[STM32F4 catalog](https://www.st.com/en/microcontrollers-microprocessors/stm32f4-series/documentation.html)
also lists RM0090, DS8626, PM0214 and ES0182. TI rows use the
[MSP430FR5994 catalog](https://www.ti.com/product/MSP430FR5994) and linked HTML
documents. All rows inherit the acquisition and rights statuses below.

| Candidate / publisher / scope | ID and title label; exact primary source | Observed metadata | Relationship and bounded value |
|---|---|---|---|
| S1 / STMicroelectronics / STM32F405xx, F407xx | **DS8626**, STM32F405/407 datasheet; [publisher source](https://www.st.com/resource/en/datasheet/DM00037051.pdf) | Catalog V12.0, 2026-04-15; indexed source describes Rev 10, November 2024. Current PDF publication date unverified. | Electrical specifications; paired with S3/S4. Older indexed table/plot leads described below must not be assigned to V12 without inspection. |
| S2 / STMicroelectronics / STM32F415xx, F417xx | **DS8597**, STM32F415/417 datasheet with crypto; [publisher source](https://www.st.com/resource/en/datasheet/dm00035129.pdf) | Catalog V10.0, 2026-09-30; indexed source identifies Rev 10. PDF publication date unverified. | Same reference/errata set as S1; adds a sibling-part applicability distractor. Indexed contents include supply-current and ADC sections. |
| S3 / STMicroelectronics / STM32F405/415 and additional F4 parts | **RM0090**, advanced Arm-based 32-bit MCU reference manual; [publisher source](https://www.st.com/resource/en/reference_manual/rm0090-stm32f4xx-reference-manual-stmicroelectronics.pdf) | Catalog V22.0, 2026-05-28; indexed cover instead says Rev 21, June 2024. Current PDF publication date unverified. | Indexed introduction names F40x/F41x datasheets, errata and PM0214. Broad scope requires explicit part/peripheral filters. |
| S4 / STMicroelectronics / STM32F405/407xx, F415/417xx | **ES0182**, device errata; [publisher source](https://www.st.com/resource/en/errata_sheet/dm00037591.pdf) | Catalog V19.0, 2026-07-19; indexed cover says Rev 19, July 2026. | Cover explicitly relates limitations to the datasheet and RM0090. Device-marking/REV_ID tables and per-silicon limitation matrices support applicability review. |
| S5 / STMicroelectronics / STM32 Cortex-M4 core | **PM0214**, MCU/MPU programming manual; [publisher source](https://www.st.com/resource/en/programming_manual/DM00046982-.pdf) | Catalog V11.0, 2025-02-27; indexed source says Rev 10. PDF publication date unverified. | Explicitly referenced by S3; core/register descriptions complement peripheral documentation. Optional expansion, not a second independent errata set. |
| T1 / Texas Instruments / MSP430FR599x, FR596x | **SLASE54**, mixed-signal MCU datasheet; [HTML source](https://www.ti.com/document-viewer/MSP430FR5994/datasheet) | HTML SLASE54D, March 2016–January 2021; catalog Rev D, 2021-01-15. | Catalog links T2/T3; HTML scope includes FR5994 and sibling devices. Current, voltage, mode and ADC conditions provide table-review candidates. |
| T2 / Texas Instruments / MSP430FR5994 | **SLAZ681**, microcontroller errata; [HTML source](https://www.ti.com/document-viewer/lit/html/SLAZ681) | HTML SLAZ681O, September 2015–August 2021; catalog Rev O, 2021-10-21. | Functional-advisory table explicitly marks silicon Rev C, including ADC/clock/serial advisories. Document Rev O is not silicon Rev C. |
| T3 / Texas Instruments / FR58xx, FR59xx, FR6xx | **SLAU367**, family user guide; [HTML source](https://www.ti.com/document-viewer/lit/html/SLAU367) | HTML SLAU367P, October 2012–April 2020; exact publication day unverified. | FR5994 product page expressly directs readers here for module descriptions; HTML device list includes FR5994. Other listed parts are not automatically in the pilot. |

For every candidate: metadata observed on 2026-11-30; PDF retrieval date =
**not acquired**; local path = **none**; SHA-256 = **not computed**;
human evidence review = **unreviewed**; permitted ingestion/derived sharing/
redistribution = **unknown pending review**. Publisher terms are ST or TI as
specified below. No count in this table means eight acquired or approved PDFs.

## Relationship and modality evidence

The two proposed triples are **S1–S3–S4** and **T1–T3–T2**.
For ST, [ES0182's indexed first page](https://www.st.com/resource/en/errata_sheet/dm00037591.pdf#page=1)
directly names RM0090 and the datasheet, while
[RM0090's indexed introduction](https://www.st.com/resource/en/reference_manual/rm0090-stm32f4xx-reference-manual-stmicroelectronics.pdf#page=1)
names related datasheet/errata classes and PM0214. For TI, the catalog and
SLAU367 device list establish the document-level association; the
[SLAZ681 HTML advisory matrix](https://www.ti.com/document-viewer/lit/html/SLAZ681)
establishes silicon-specific relevance. Individual correction-to-manual-section
edges remain unreviewed. These are proposed `references`/`qualifies` candidates,
not blanket `supersedes` rules.

| Publicly described evidence | What it supports now | What remains unknown |
|---|---|---|
| [DS8626 indexed Rev 10, page 92](https://www.st.com/resource/en/datasheet/stm32f405zg.pdf#page=92): backup-domain current table and temperature plot | A merged-header table with voltage/temperature, typical/max distinctions and characterization footnote is a useful extraction candidate. | Current-revision page mapping, rendering quality and extraction fidelity. The indexed plot describes several voltage curves: treat it as a negative graph case under the present single-curve gate. |
| [DS8597 indexed contents](https://www.st.com/resource/en/datasheet/dm00035129.pdf#page=5) | Supply-current and ADC sections are discoverable targets. | No selected table or graph has been visually inspected. |
| [TI datasheet contents](https://www.ti.com/document-viewer/MSP430FR5994/datasheet), sections 8.4–8.10 and 8.12 | Current tables/characteristic sections and condition-specific peripheral specifications exist as public HTML navigation. | Direct subsection fetches returned cache misses during this research; curve count, axes, resolution, monotonicity and readable legends are not verified. |
| [ES0182 indexed limitation matrix](https://www.st.com/resource/en/errata_sheet/es0182-stm32f405407xx-and-stm32f415417xx-device-limitations-stmicroelectronics.pdf#page=4) | Silicon-revision columns create an applicability-table candidate. | Human-approved interpretation of status symbols and each selected limitation. |

No supported real graph is confirmed. Do not fill the graph-numerical stratum
with unsupported plots or count abstention cases as successful numerical extraction.
Dates alone never resolve a conflict; compare part, package, silicon, conditions,
parameter and min/typ/max role before proposing an override.

## Historical revision search: leads, not acquired pairs

Bounded searches covered DS8626 Rev 10, RM0090, PM0214 historical versions,
SLASE54C and SLAZ681N on publisher domains. Results are not an exhaustive archive
audit. No two PDF byte sequences were obtained, so **zero immutable revision
pairs are verified**.

| Lineage | Evidence located | Availability conclusion |
|---|---|---|
| DS8626 | Current catalog V12.0 versus indexed ST Rev 10; the [indexed revision-history page](https://www.st.com/resource/en/datasheet/stm32f407ig.pdf#page=204) identifies 2024-11-08 for Rev 10. Search also surfaced a [revision-named regional-site lead](https://www.stmcu.jp/wp/wp-content/uploads/2017/08/DS8626_Rev10.pdf). | Promising genuine-history lead, not a verified downloadable pair. Regional-site provenance, terms and actual returned revision need review; no acquisition attempted. |
| DS8597 | [Lowercase-path indexed Rev 10](https://www.st.com/resource/en/datasheet/dm00035129.pdf#page=5) versus [uppercase-path indexed Rev 9](https://www.st.com/resource/en/datasheet/DM00035129.pdf#page=126). | Case differences and stale indexes do not prove two independently available files. Historical pair unlocated as stable acquired artifacts. |
| RM0090 / PM0214 | Catalog V22/V11 versus indexed Rev 21/Rev 10 at the respective source links above. | Current-versus-index mismatch only. No independently verified historical pair. Community-uploaded attachments were not promoted to authoritative corpus sources. |
| SLASE54 / SLAZ681 / SLAU367 / ES0182 | Current sources identified; older TI revision search did not establish an authoritative standalone historical file in this bounded pass. | Historical pairs unlocated. A revision-history section or silicon revision matrix is not an older document artifact. |

If future authorized acquisition cannot establish genuine pairs, report reduced
real-document version coverage. Do not relabel synthetic revision fixtures as
manufacturer revisions or count sibling part datasheets as revision pairs.

## Rights review remains open

- **ST:** [Terms of Use](https://www.st.com/content/st_com/en/about/terms-of-use.html)
  describes personal browsing/access permission and restrictions on copying,
  modification and distribution. The [ES0182 notice](https://www.st.com/resource/en/errata_sheet/es0182-stm32f405407xx-and-stm32f415417xx-device-limitations-stmicroelectronics.pdf#page=45)
  is a document-specific review pointer. Neither observation is approval for
  this project's ingestion or publication.
- **TI:** [Online Terms of Use](https://www.ti.com/en-us/legal/terms-conditions/terms-of-use)
  contains conditional non-commercial/personal-use permission, retention-of-notice
  requirements, service-specific terms and automated-extraction restrictions.
  The existence of that grant is observed; its applicability to Errata's parsing,
  model inputs, crops, annotations, public benchmark and redistribution remains
  **unknown/unreviewed**.

This is a review queue, not legal advice. Public accessibility is not project
approval. Record a human decision separately for local originals, extracted text,
images/crops, embeddings, annotations, model-provider transfer and public release.
Keep vendor artifacts out of Git; default to metadata and separately permitted
synthetic fixtures until the relevant uses are reviewed.

## Smallest proposed pilot and human decisions

**Pilot:** six documents, S1/S3/S4 plus T1/T2/T3, after rights and acquisition
approval. This is the smallest proposed set with a datasheet/manual/errata triple
for each family. Start with the current listing for each identity, but only freeze
revisions after inspecting acquired bytes. Keep S2/S5 as two expansion candidates
to reach the eight-document discovery scope; six acquired documents would still
be below the eventual 8–12-document corpus target.

For the phase-2 extraction experiment, propose a 20-page sample across the six
documents, containing at least 10 distinct tables, plus prose/diagrams and negative
graph examples. Actual pages, counts and quality remain unselected. Restrict the
first questions to STM32F405 and MSP430FR5994 with explicitly recorded package,
silicon and operating conditions. No sample or question is human-reviewed yet.

Required decisions before ingestion/evaluation:

1. Rishi chooses the family/part scope and six-document pilot versus all eight.
2. A responsible human reviews the exact permitted uses and document notices;
   decides which artifacts, if any, may leave the local machine or be published.
3. Authorize PDF acquisition separately; record URL, retrieval time, actual cover
   revision/publication date and SHA-256 of each obtained file. Resolve metadata
   discrepancies rather than silently replacing catalog dates.
4. Select page samples, inspect ten tables and label extraction failures with
   headers, units, footnotes and conditions retained; verify HTML/PDF mappings.
5. Review individual errata links and silicon applicability. Choose whether to
   pursue the historical leads or explicitly reduce version-comparison coverage.
6. Inspect candidate plots against the existing graph contract. If none qualify,
   keep the graph-numerical milestone incomplete rather than expanding the gate.
7. Allocate human labeling time, approve questions/tolerances and lineage-aware
   splits, then freeze corpus/model/prompt/config identities before evaluation.
   Do not tune on the locked test set or infer cross-family generalization from
   these two families.

Learning exercise: compare one approved datasheet table with its errata entry;
write down the document revision, silicon revision, conditions and missing
evidence before deciding whether an override is justified. Keep the exercise
proposal distinct from a completed reviewed label.

## Research verification and scope

`python3 -m venv .venv` created the local documentation environment; no dependency
packages were installed. `.venv/bin/python scripts/check_docs.py` passed for
18 Markdown files (required files and local links exist); `git diff --check`
also passed. These are documentation checks, not application tests or external
link availability tests. This research does not require new user setup steps.

Primary catalogs and HTML documents were browsed; publisher PDF descriptions
were inspected through search results only. A supplementary Python HTML fetch
failed certificate verification; a curl/HTML-parser attempt also failed. Neither
was bypassed, and no PDF fetch was attempted. Browser-source discovery supplied
the evidence above. No application suites/builds or service smoke were run for
this doc-only worker slice; main-checkout integration gates remain the
coordinator's responsibility. No scope deviation or product change is proposed.
