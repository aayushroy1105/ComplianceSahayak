# Gazette source coverage and activation gate

The [PDF inventory](PHASE_10_SOURCE_INVENTORY.json) covers all 41 supplied PDFs.
This phase rehashed every original and reused the page-preserving Phase 9
extraction only where the hash matched. All 196 pages have captured text,
including 126 scanned pages processed with local OCR. An English capture of a
bilingual page does not establish the accuracy of the Hindi version or tables.
There are no byte-identical duplicates. Extracted Gazette number and date-line
fields are discovery metadata and can include references to other notifications.

| Source IDs in inventory | Scope | Verification and use |
| --- | --- | --- |
| 29 | Principal G.S.R. 202(E), published 9 March 2011 | Original Chapter II and Rule 6 excerpts checked visually against pp. 41–45. Kept as source references pending amendment consolidation. |
| 17–28, 39, with the numbering gaps corresponding to other years | Early amendments and corrigendum | Page captures indexed. Reconcile text changes and applicability before executable use. |
| 13, 31, 34, 40, 2, 37, 3, 9, 14, 30 | 2021 amendment, 2022 revisions, commencement and extension chain | The 2021 amendment's intended 1 April 2022 commencement was repeatedly revised. The supplied chain leads to 1 January 2024. The changes to dates, retail and unit price, and omitted standard-package provisions must be reconciled at provision level. |
| 33, 8 | Electronic-product QR notification and revised provisos | Three July 2022 provisos plus consumer care were revised by G.S.R. 456(E) on 23 June 2023. The review catalogue includes revised party, generic-name and consumer-care text. Dimensions and conditional QR evidence need additional coverage. |
| 1, 4, 32 | Loose garments, package definitions, later changes and garment advisory | Gazette text includes the original garment exemption and its retained declarations. Phase 10 checked G.S.R. 722(E) p. 4 for warranty servicing, electronics manufacturing date and grouped-package unit-price provisos. The replacement to Rule 26(f)(iii) and insertion of Rule 26(g) need full reconciliation. The advisory is guidance. |
| 5, 6, 7, 10 | Edible oil measurement SOP, vehicle fuel capacity, farm produce and medical devices | Preserve as separate technical or product-specific source material. Determine authority, scope and interaction with governing legislation before use. |
| 15, 16 | 2025 special provisions, including pan masala | Captured. Determine amended terms and pan masala commencement before executable use. |
| 11, 12 | E-commerce country-of-origin filters | Verified inspection-date transition from 1 July 2026 to the substituted text on 1 July 2027. Package photographs cannot verify a searchable and sortable online filter. |
| 35 | Bonded-warehouse import labelling | Verified G.S.R. 418(E), 29 May 2026. Requires qualifying warehouse, certification and stage evidence. |
| 36 | Cosmetics and toiletries panel marking | Verified G.S.R. 826(E), 21 September 2026. Requires panel and product-origin evidence. |
| 38, 41 | Advisory and guidelines | Page captures retained. Do not execute as binding legislation without tracing authority and legal effect. |

The [principal rules excerpts](PHASE_10_PRINCIPAL_RULES_EXCERPTS.json) preserve
original wording and page references with an explicit source-only status. The
[Gazette review catalogue](../../apps/backend/app/legal/gazette_review.json)
contains 11 versioned, page-cited evidence-review provisions. Their applicability
checks do not infer an exemption from a title or assume a violation from absent
OCR. The existing active live version is unchanged.

Before promotion, obtain independent legal review of the complete chronological
consolidation, the scope and effective date of each provision, omitted/superseded
text and external legislation such as food and excise rules. Require reviewed
positives, violations, exemptions, conflicts, missing-evidence cases and boundary
dates for each executable requirement. Some verification needs physical label
coverage, QR payload, manufacturing/warehouse context, or an online listing.

For a future verified release, stage an immutable catalogue and passing fixtures
in a disposable database. Back up the target database and evidence together,
record the previous active version, stop writes during the activation window,
and run the version-specific activation with an explicit target configuration.
Check readiness, assessment versions and citation outputs before reopening.
Existing assessments remain immutable, and the activation path invalidates
current projections so officers can reassess under the new version. Use a new
immutable version if reverting legal content. The current partial catalogue is
for disposable evidence-review testing.
