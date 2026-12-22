# ComplianceSahayak final remediation engineering report

Audit and verification cutoff: 1 December 2026.

**Engineering disposition.** The repository now contains an opt-in, evidence-bound candidate assessment workflow. It captures officer observations, evaluates bounded predicates, and persists historical findings with the exact rulebook version and source digests. All 24 E-coded IDs run bounded checks. The 15 R-coded IDs capture explicit branches and keep the legal interpretation open. Seven H-coded records route historical, statutory or administrative material without package findings. This closes the Phase 10D unbound-reference defect. Full nationwide source reconciliation, all exemption branches, and a true package hierarchy remain incomplete.

**Legal decision readiness.** Zero provisions, categories or jurisdictions received qualified approval. Candidate assessments remain `INCONCLUSIVE` at dossier level. Use the candidate on disposable state for supervised evidence and audit demonstration. The active system assessment, officer decision and dossier lock remain on the existing workflow.

## Repository baseline and runtime

The job began on `main` at `e775e81756b037ad56c68145aa9e65aee1159f97`. Optional Git index writes were disabled for inspection. The baseline contains 329 porcelain status records and a 502,507-byte staged diff covering 37 files. That staged work predated this assignment. The raw index SHA-256 was `f62e9fb54212cef7eea8886876aa96f6906d8b7956aae975479fe85c88447033`. Staged and unstaged binary diffs, path/mode/blob entries and untracked path lists were retained in the temporary work directory. The branch and raw index values were rechecked along with byte-for-byte comparisons of the staged entries and staged diff.

The active checkout uses `apps/frontend` for the React/Vite officer portal, `apps/backend` for FastAPI and PostgreSQL, `services/ai-ocr/ai` for extraction, and `services/ai-ocr/ocr_service` for PaddleOCR. The earlier source and engineering reports document how this differs from the older tracked layout. Existing declaration, evidence, report, decision, audit, and ruleset records continue to use their original runtime paths. [Phase 9](PHASE_9_IMPLEMENTATION_REPORT.md) · [Phase 10B](PHASE_10B_ENGINEERING_REPORT.md) · [Phase 10C](PHASE_10C_ENGINEERING_REPORT.md) · [Phase 10D](PHASE_10D_ENGINEERING_REPORT.md) · [Defect inventory](PHASE_10D_FINAL_GAP_ANALYSIS.md)

## Sources, reconciliation and provision counts

The inherited ledger contains 68 source records and 139 provision rows. The supplement adds 11 source records, supplies bytes for the two unresolved records, and adds 181 provision or procedure rows. The combined inventory is 79 source records and 320 rows. Records can represent a second copy of an instrument or a dated compendium. Provision rows can represent historical language, guidance or an amendment operation. There is still no established denominator of all substantive operative clauses.

All 15 previously unlinked PDFs now have machine-readable links. These cover the wrapper transitions, food references, original and substituted schedule quantities, handloom thread, compounding, buyer definitions, LPG checking, cosmetics marks, essential-commodity pricing and guidance. The source work includes individual original and replacement Second Schedule entries, the Third and Fourth Schedule entries, and the nine original First Schedule Table I cells. Visual review confirmed that the printed original Fifth Schedule table specifies 32 below 4,000 and 80 above 4,000, with no printed equality branch. Delhi PDF page 190 rendered blank and has no embedded image object. Sixth and Seventh Schedule procedures and several retained amendments still contain grouped rows. Existing 1,637 navigation pages and 356 unreconciled text captures were not all disposed at clause level. [Source supplement](../legal/REMEDIATION_SOURCE_LEDGER.json)

### The two primary-source gaps

- **G.S.R. 910(E).** Retrieved the two-page eGazette PDF and visually checked the equivalent Hindi and English Gazette pages in the Tripura High Court compilation. The issue and notification are dated 29 December 2022. The Gazette identifier and signing stamp show 30 December. The instrument commences on publication and substitutes **1 February 2023** for **1 January 2023** in G.S.R. 226(E) Rule 1(2), following G.S.R. 859(E). PCR-02 replaces the February target. The recovered instrument changes the commencement target and supplies no new label text. The broader Rule 6(1)(d) transition still needs controlling-event and lot treatment before a dated production finding. [Direct Gazette](../legal/sources/remediation/pcr-910-direct.pdf) · [Court compilation, pp. 40–41](../legal/sources/remediation/pcr-910-tripura-high-court-compilation.pdf)
- **FSSAI Labelling and Display Regulations, 2020.** Retrieved the 48-page primary Gazette from the issuer’s legacy host and confirmed matching SHA-256 on the direct eGazette copy. The notification is dated 17 November, the issue 18 November, and the Gazette identifier 10 December 2020. Regulation 1(3) distinguishes commencement, the one-year compliance period and the Chapter III date of 1 January 2022. Reconciliation must account for later enforcement directions. The original Regulation 10 requires net quantity on the non-retail label and lists nutrition information in the alternate documentation clause. The March 2026 amendment substitutes 10(1) and 10(2), moves quantity to traceable alternate disclosure and adds a route for unlabelable transport units. Its candidate interval starts 1 July 2027. The August 2025 amendment separately substitutes coffee-chicory declarations from 1 July 2026. The November 2026 milk-logo amendment does not supply the predecessor texts for the non-retail and sweetener clauses. The source ledger preserves these dated texts. The candidate routes unresolved historical cases to review. [2020 Gazette](../legal/sources/remediation/fssai-labelling-and-display-2020-gazette.pdf) · [August 2025 Gazette](../legal/sources/remediation/fssai-labelling-first-amendment-2025-gazette.pdf) · [September 2025 issuer compendium](../legal/sources/remediation/fssai-labelling-and-display-compendium-2025-09-09.pdf)

### Wider sector and jurisdiction research

Retained and hashed the principal FSSAI Packaging Regulations, infant-nutrition issuer compendium, two scanned labelling directions, a CPCB plastics document and the February 2025 battery amendment. Captured parts of the packaging ink rule, infant-nutrition scope, and the battery EPR and metal-marking relief. The battery Rule 26 cross-reference modifies clause (ia). Its QR and brochure routes and its Cd and Pb thresholds have distinct ledger entries. The directions and plastics scan still need complete readback. Remaining sector work includes Act corrigenda and implementation instruments, CBIC AEO and clearance procedures, further FSSAI amendments, operative DPCO and NPPA orders, drug and device amendments including H2 and the UDI appointed date, cosmetics changes, COTPA warnings, later plastics and battery chains, product-specific QCOs, and other applicable sector instruments. Some of those are source-discovery or reconciliation work that engineering can continue. [Source supplement](../legal/REMEDIATION_SOURCE_LEDGER.json)

All 36 jurisdictions were searched for official excise and labelling sources. The matrix records partial text review for Delhi, Maharashtra and Tripura. Maharashtra's retained circular supplies a dated online approval route for K and L forms. Tripura's memorandum supplies the filing and financial-year rules and separate label particulars. The other 33 remain `NOT_REVIEWED` for operative jurisdictional scope. Failed retrievals and official discovery leads are explicit. No jurisdiction has verified comprehensive coverage, price schedule reconciliation or an executable candidate local-law rule. Agricultural-market research is still incomplete. [Jurisdiction coverage](../legal/REMEDIATION_JURISDICTION_COVERAGE.md)

## Rulebook and evidence workflow

The generator reconciles the 24 E IDs by reading the gap table and fails on any missing or extra ID. It also checks the 15 R, seven H and 26 S counts, verifies retained source bytes, and pins the inherited catalogue, source ledgers and evaluator. Rebuild verification compares bytes. The rulebook stores independent audit and qualification fields. Published Phase 10D materials remain available for historical reproducibility. [Generator](../../scripts/verification/build_remediation_rulebook.py) · [Bundled candidate](../../apps/backend/app/legal/remediation_review_v1.json)

The E rows run narrow checks with clause-level source citations, dated scope, success and adverse branches, and missing or conflicting evidence. Several require verified officer observations of complete panels, classes, applicability or legal channels. The calculations cover selected quantity intervals, seven preceding financial years and Form IA calendar-month timing. The electronics, garment, food, cosmetic and administrative branches retain separate facts for the conditions shown in the rulebook. This is 24 bounded executable rows. It does not establish that every sub-clause in those rows has been consolidated or independently qualified.

All 15 R rows expose evidence and bounded sub-checks alongside the unresolved reading. The seven H routes distinguish amendment records, historical references, administrative material and statutory routing. The catalogue records known effective intervals. Candidate results distinguish outdated versions and events outside an operative interval. Five previously executable checks now consume typed and dossier-bound facts. The 26 S rows keep their outstanding source dependencies. The [review package](../legal/REMEDIATION_REVIEW_PACKAGE.md) lists the precise interpretation decisions.

All 17 exemption families have a current disposition and surviving duty list. The candidate runs bounded electronic, cosmetic, mixed package, export, pan masala and loose garment branches, among others. Chapter II quantity and named-bag thresholds are interpretation checks. Wholesale, full AEO and State excise routes remain open. Infant nutrition has a separate candidate record. Full legal consolidation and a complete positive, negative, boundary and missing-evidence suite for every family remain open. [Exemption register](../legal/REMEDIATION_EXEMPTION_REGISTER.md)

### Evidence and persistence

The candidate API binds each submission to a server-known dossier, product, root package, rulebook, declaration and evidence revision. It requires an explicit legal event date. It also requires evidence roles, source bytes and hashes and makes listing seller, identity and observation time relevant to listing evidence. A printed QR scan instruction binds to the QR source it refers to. Candidate evidence includes decimal quantities, canonical units, surfaces, notes, locations, uploader, actor and verification status. It detects contradictory verified facts, wrong source role, unverified facts, wrong subject, jurisdiction changes and stale revisions. A legal event date does not default to inspection date.

The `remediation_assessments` table stores a canonical digest, append-only snapshot and actor. An ordinary audit event links the snapshot ID and digest. A new assessment for the same scope supersedes prior candidate observations. Old assessments remain available as JSON reports. The candidate uses existing officer authorization and dossier write locking. It does not produce an officer decision or satisfy the ordinary lock guard. Migration `d36f930ea17c` adds a trigger rejecting edits and deletes and refuses downgrade while candidate history exists.

The root-package identity fallback is dossier-based. Child packages, independent certificate validation, matching QR contents by automatic decoding, and native multi-page document ingestion remain open. The API captures corresponding officer attestations with existing controlled images. It cannot establish authenticity or independence of evidence merely from the persisted checksum. Historical finding snapshots are retained. The candidate registry exposes one bundled version, so a future second release needs a version retention and selection rehearsal. [Evidence contract](../architecture/backend/REMEDIATION_EVIDENCE_CONTRACT.md)

## Verification

| Suite or check | Final result |
| --- | --- |
| Full backend on disposable PostgreSQL | 209 passed, 0 failed, 0 skipped |
| Candidate tests included in backend count | 28 passed, including all 24 E IDs, source generation, typed normalization, linked QR, and PostgreSQL lifecycle |
| Backend acceptance against isolated real AI and PaddleOCR services | 3 passed, 0 failed, 0 skipped |
| AI and extraction | 197 passed, 0 failed, 0 skipped |
| OCR with the gated PaddleOCR smoke enabled | 185 passed, 0 failed, 0 skipped |
| Frontend unit and CSS build regression | 8 passed, 0 failed, 0 skipped |
| TypeScript | Passed with `tsc -b --noEmit` |
| Vite production build | Passed. Vite reported a bundle-size warning. |
| Chrome officer, map and candidate tests | 7 passed, 0 failed, 0 skipped |
| PostgreSQL migration | Applied from the original head, then downgrade and re-upgrade on empty candidate history |
| PostgreSQL restore and guard | Restored a disposable dump into a second database. Both final candidate snapshots and their digests matched byte for byte. Append-only update and populated-history downgrade were rejected. |
| Candidate generation and integrity | Regenerated candidate and checked byte equality, source files and evaluator digest |
| Reports and locks | Tested ordinary reports, JSON candidate download, exact ordinary acknowledgment, stale history, read after lock, and candidate edit denial while locked |

The backend candidate lifecycle uses synthetic label and document images, a mocked OCR response, officer declarations and typed evidence. The separate live recognition replay used project synthetic photos against real local OCR. Chrome verifies officer login, evidence attachment, typed fact entry, candidate result and export, and the ordinary decision and lock at tablet width. Covered trust boundaries include cross-dossier, wrong product, hash mismatch, wrong role, conflicting observations, changed legal version and wrong jurisdiction. Some conditions are tested at the generic contract level. A complete rule-by-rule Cartesian test matrix and representative independently checked legal scenarios remain outstanding. [Candidate tests](../../apps/backend/tests/test_remediation_review.py) · [Chrome candidate test](../../apps/frontend/tests/remediationReview.test.mjs)

### OCR evidence limits

The remediation adds tooling to validate frozen manifests, original image hashes, package design splits, independent blind annotation records and adjudication. It scores recognition errors, normalized field accuracy, out-of-frame emissions, abstention, localization, confidence and group bootstrap intervals. No recognition or extraction model change was made from synthetic data. Independent denominator remains **0 packages, 0 real holdout images, 0 adjudicated slots**. Independent results require permissioned complete package photographs, two blinded annotators, a separate adjudicator and a frozen representative holdout. [OCR status](../development/PHASE_10D_OCR_FINAL_STATUS.md) · [Validation protocol](../development/PHASE_10C_OCR_VALIDATION_PROTOCOL.md)

## Preservation and exact files changed

The live demo was never connected to, restarted, reseeded, migrated, activated or used for test evidence. All DB operations targeted a new temporary PostgreSQL cluster on port 55693. Backend, OCR and AI tests used ports 55694–55696, with separate frontend previews and evidence, model and index directories. No live database equivalence comparison was run. No recovery checkout was accessed. Branch, HEAD, raw index, staged entries and staged diff comparisons passed. The only tracked unstaged diff change was the generated project-memory summary. The task performed no staging, commits, pushes or history rewrites.

Existing paths modified:

- `apps/backend/app/api/router.py`
- `apps/backend/app/core/config.py`
- `apps/backend/app/models/__init__.py`
- `apps/backend/tests/test_database.py`
- `apps/frontend/src/pages/officer/DeclarationReview.tsx`
- `docs/development/PHASE_10C_OCR_VALIDATION_PROTOCOL.md`
- `docs/development/PHASE_10D_OCR_FINAL_STATUS.md`

New repository paths:

- `apps/backend/alembic/versions/d36f930ea17c_remediation_assessments.py`
- `apps/backend/app/api/routes/remediation.py`
- `apps/backend/app/legal/remediation_review_v1.json`
- `apps/backend/app/models/remediation.py`
- `apps/backend/app/services/remediation_review.py`
- `apps/backend/tests/test_remediation_review.py`
- `apps/frontend/src/pages/officer/RemediationReview.tsx`
- `apps/frontend/tests/remediationReview.test.mjs`
- `docs/architecture/backend/REMEDIATION_EVIDENCE_CONTRACT.md`
- `docs/legal/REMEDIATION_EXEMPTION_REGISTER.md`
- `docs/legal/REMEDIATION_JURISDICTION_COVERAGE.md`
- `docs/legal/REMEDIATION_REVIEW_PACKAGE.md`
- `docs/legal/REMEDIATION_SOURCE_LEDGER.json`
- `docs/project/FINAL_REMEDIATION_ENGINEERING_REPORT.md`
- `scripts/verification/build_remediation_rulebook.py`
- `services/ai-ocr/ai/tools/score_independent_holdout.py`
- `services/ai-ocr/ai/tests/test_independent_holdout.py`

New public PDFs under `docs/legal/sources/remediation/`:

- `battery-2025.pdf`
- `fssai-2021-extension.pdf`
- `fssai-2022-extension.pdf`
- `fssai-infant-compendium.pdf`
- `fssai-labelling-and-display-2020-gazette.pdf`
- `fssai-labelling-and-display-compendium-2025-09-09.pdf`
- `fssai-labelling-first-amendment-2025-gazette.pdf`
- `fssai-packaging.pdf`
- `maharashtra.pdf`
- `pcr-910-direct.pdf`
- `pcr-910-tripura-high-court-compilation.pdf`
- `pwm-2025.pdf`
- `tripura.pdf`

Project-memory tools updated `.projectmem/summary.md` and the ignored `.projectmem/events.jsonl`, and recorded the defect and resolution in `.projectmem/issues/0029-phase-10d-candidate-accepts-unbound-evidence-ref.md`.

## Separate acceptance decisions

**A. Engineering completion.** The candidate API, officer capture, immutable evidence snapshots, bounded predicates, independent decisions, staleness, history retrieval and JSON export are implemented and verified in disposable workflows. Engineering can still complete the systematic clause and amendment inventory, develop an independently bound child package and attachment graph, add the remaining exemption and sector checks, improve historical registry/version selection, and broaden source-based and real-evidence verification. The supervised demonstration supports running saved evidence and comparing provisional findings to the ordinary officer workflow.

**B. Legal decision readiness.** No provision in the candidate is approved for production decisions. Qualified reviewers must resolve the explicit interpretation and evidence questions and independently review source scope, dates, lot transitions, exemptions and parallel laws. Official documents or authenticated historical copies still need to be found for some source-dependent rows. Product-specific licence, transaction, package and price evidence is required for applicable decisions. Real OCR accuracy remains unmeasured until independent annotated evidence is supplied.

## Disposition of all 77 inherited candidate IDs

### Bounded engineering predicates (24)

`electronics-party`, `electronics-name`, `electronics-contact`, `garment-scope`, `warranty-spares`, `electronics-manufacture-date`, `grouped-package-unit-price`, `retail-product-name`, `retail-origin`, `outer-inner-declarations`, `pan-masala-small-pack`, `cosmetic-import-registration`, `export-domestic-sale`, `cosmetic-place-of-manufacture`, `food-nonretail-label`, `food-nonretail-alternative-docs`, `food-sweetener-warning`, `dpco-price-list-evidence`, `dpco-records`, `dpco-launch-form`, `registry-2026`, `online-loose-commodities`, `edible-oil-dual-unit-text`, `electronics-size-qr`.

### Interpretation-led branches (15)

`cosmetic-mark`, `retail-perishable-date`, `chapter-ii-exclusions-2017`, `pan-masala-material`, `fast-food-restaurant`, `device-declaration`, `cosmetic-expiry-declaration`, `cosmetic-quantity-small`, `food-raw-minimally-processed`, `food-supplements-dietary-use`, `food-logo-small-area`, `food-nonretail-identifier`, `food-nonretail-legibility`, `food-pan-masala-ad`, `food-sweetener-repeat`.

### Historical, administrative and routing records (7)

`original-retail-date`, `jan-legal-metrology-enforcement`, `original-chapter-ii-exclusions`, `historic-small-package`, `food-omit-prior-entry`, `device-udi`, `act-packaged-declarations`.

### Outstanding source reconciliation (26)

`import-stage`, `retail-party`, `retail-quantity`, `retail-price`, `retail-importer`, `retail-contact`, `retail-manufacture-amendment`, `food-party-explanation`, `dpco-formulations`, `milk-logo-2028`, `alcohol-price-excise`, `cosmetic-hazard`, `food-fortification`, `food-warning-terminology`, `delhi-excise-bottle-label`, `device-shelf-and-outer-label`, `device-licensed-import-small-label`, `device-export-label`, `device-import-shelf-life`, `dpco-pack-price`, `dpco-price-and-launch`, `battery-schedule-i-marks`, `drugs-schedule-labelling`, `device-udi-appointed`, `act-advertised-quantity`, `plastic-pan-tobacco`.

### Previously executable predicates now bound to evidence (5)

`ecommerce-filter-initial`, `ecommerce-filter-substituted`, `cosmetic-batch-small`, `cosmetic-ingredient-small`, `food-infant-rda-and-servings`.
