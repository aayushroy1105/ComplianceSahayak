# Phase 9 engineering report

29 November 2026

The map, officer review interface, and OCR recovery changes are ready for local testing. The page-cited Gazette catalogue passed the complete inspection workflow in a disposable database. The live demo retains its previously active assessment version. Full legal consolidation and broader OCR accuracy validation remain open.

## Map

The demo defaults to local-only image requests. OpenStreetMap requires the controller's explicit `--online-map` build and proxy option. A separate bug caused the first failed tile request to replace the entire map even when the provider returned other tiles. Map View now keeps successfully loaded tiles, falls back to recorded coordinates and dossier links after a total initial failure, and offers an explicit retry. Marker popups show product, manufacturer source, status, decision, and dossier link. Leaflet still provides pan, zoom, and attribution.

Chrome used the real OpenStreetMap raster endpoint on the disposable demo at 1440 × 960 and 1024 × 768. It received HTTP 200 tiles, kept the map after one deliberately blocked request, zoomed, and opened a genuine stored inspection marker. Blocking all requests produced a location list and retry button. Restoring access loaded the map again. The original demo retains the offline default so its recorded coordinates do not drive third-party tile requests. See the [local demo runbook](../deployment/LOCAL_DEMO_RUNBOOK.md).

## OCR and evidence

Before this phase, the OCR service already used Paddle document orientation and text-line orientation, a bounded full-image inference, tiled and region recovery, crop upscaling and sharpening, low-contrast/dot-matrix enhancement, and rotated edge crops. Geometry maps detections back to the decoded source image. Non-invertible document unwarping is disabled during package recognition because the result must remain traceable to the original pixels. The extractor organizes blocks by source image, label, and spatial relationships, and then applies field-specific parsing and arbitration. The backend stores the OCR snapshot separately from officer corrections.

A rotated edge crop misread the end of a strong full-image line as one or two extra letters. The merge now rejects such fragments only when they overlap a confident long full-image line. It retains isolated edge text and short numeric values. Blanket low-resolution upscaling was evaluated and rejected on this sample because it worsened word error and field accuracy. The existing model and recovery configuration remain in use. This work did not validate new perspective-correction, deskew, or independent-model policies.

The workflow API and Declaration Review now display original recognized and normalized values, extraction/review status, the OCR score, and source image and region when present. Officer revisions continue preserving the source snapshot and original evidence bytes. A high OCR score is not proof of a legal declaration or compliance.

### OCR benchmark

The benchmark is reproduced by [benchmark_package_ocr.py](../../scripts/verification/benchmark_package_ocr.py) using the same synthetic transcript rendered clean, half-size, faint, 90-degree rotated, and seven-degree skewed. Character and word error use normalized label text, with known fixture orientation applied when ordering blocks. Exact match uses nine field labels. Date accuracy uses both tagged dates on every variant. The bad-value rate is measured among emitted fields. The Brier score is conditional on emitted predictions and is diagnostic only.

| Mode | CER | WER | Field exact / label recall | Date exact | Incorrect emissions | Emitted mean score / Brier | Mean latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy OCR path | 1.23% | 3.0% | 88.9% / 88.9% | 100% | 0/40 | 99.01% / 0.0004 | 3.74 s |
| Phase 8 enhanced baseline | 2.80% | 5.0% | 88.9% / 88.9% | 100% | 0/40 | 99.15% / 0.0003 | 5.03 s |
| Enhanced plus blanket upscaling | 2.94% | 7.0% | 86.7% / 86.7% | 100% | 0/39 | 98.91% / 0.0004 | 5.67 s |
| Enhanced with edge fragment guard | 2.53% | 4.0% | 88.9% / 88.9% | 100% | 0/40 | 99.15% / 0.0003 | 5.96 s |

Consumer Care abstained on the reserved synthetic `.test` address. This fixture contains no true absent declarations and too few independent products to estimate false-positive rates, confusion between fields, or real confidence calibration. The benchmark supports a narrow transcription improvement over the previous enhanced path. It does not show an increase in declaration accuracy or a latency improvement. The older path did better on this small label, but the experiment does not justify reverting the existing region and dot-matrix recovery architecture. The existing photographed OCR traces and the independent coffee-image smoke remain complementary regression checks.

## Official sources and legal reasoning

The [source inventory](../legal/PHASE_9_SOURCE_INVENTORY.json) records all 41 PDFs and 196 original PDF pages. Embedded text covered 70 pages. Local OCR produced English text for the other 126. No file failed the final extraction pass and there are no byte-identical duplicate files. OCR, especially bilingual pages and tables, still needs visual confirmation before rule transcription. The raw numbered extracts are retained in the ignored `.phase7/phase9/` directory. The original source folder was read-only.

The 2011 principal Gazette is G.S.R. 202(E) in `8_1732871406.pdf`. Chapter II starts on PDF page 41, Rule 6 starts on page 42, and the consumer complaint declaration appears on page 45. These are original provisions and must be read with later amendments and any applicable commodity-specific legislation. The inventory distinguishes document processing from rule verification. It includes amendments, extensions, corrigenda, advisories, and technical measurement documents. Advisory and procedure text was not silently taken as a binding declaration rule.

The [structured catalogue](../../apps/backend/app/legal/gazette_review.json) contains eight checked provisions with exact transcription (whitespace normalized), Gazette number, authority, original PDF page, source hash, date, and supersession where verified.

| Provision | Source | Verified treatment |
| --- | --- | --- |
| Rule 6(1)(a), electronic-product proviso | G.S.R. 456(E), PDF p. 2 | Responsible party name on package, QR condition for related information |
| Rule 6(1)(b), electronic-product proviso | G.S.R. 456(E), PDF p. 2 | Generic name and multi-product details may be announced through the QR condition |
| Rule 6(2), electronic-product proviso | G.S.R. 456(E), PDF p. 3 | Telephone and email printed, with QR condition for other information |
| Rule 4, Explanation 2 | G.S.R. 418(E), PDF p. 3 | Import declaration review at qualifying bonded warehouses and before departure |
| Rule 6(4A)(d) | G.S.R. 826(E), PDF p. 2 | Principal display panel origin dot for named cosmetics and toiletries |
| Rule 26(f) | G.S.R. 648(E), PDF p. 2 | Finished garments and hosiery sold loose or open, with retained information requirements |
| Rule 6(10A), first version | G.S.R. 128(E), PDF p. 2 | Imported listings from July 2026 |
| Rule 6(10A), substitution | G.S.R. 312(E), PDF p. 2 | Replaces prior text from July 2027 |

The Gazette review records product identity, category, context, import state, inspection date, catalogue hash, evidence revision and image manifest. It emits observed evidence, assessment rationale, source page, exact requirement and applicability reasoning. It excludes sourced domestic-inapplicable import provisions rather than flagging missing values. Unverified context, exceptions, and absent recognition produce unresolved review and retain an Inconclusive outcome. This subset cannot defensibly produce general compliant or non-compliant decisions. The existing independent officer decision and locking policy remain in force.

The previous active ruleset and legacy AI rule/RAG paths were inventoried and retained as compatibility paths. The old evaluator and AI rule corpus have a recoverable archive under `.phase7/phase9/previous-ruleset.tar.gz`. The new version is selectable with `python -m app.services.legal_ruleset --activate --gazette-review` only after setting the correct test database configuration. Activation in a disposable database demonstrated that new assessments use the catalogue rather than the old evaluator. Do not activate this partial catalogue as a replacement for consolidated legal coverage. No live activation or database migration was performed.

Remaining legal work includes reconciling the principal rules with all amendments, exclusions, QR revisions, exemptions, product-specific interactions, effective dates, and authoritative later clarifications. Inspection photos alone do not establish package completeness, QR content, online-listing behavior, warehouse status, or all applicable exemptions. Legal review must validate any decision-grade extension.

## Interface

Reviewed dashboard, intake, dossiers, declaration editor, assessment, officer decision, locking, audit, analytics, and map in the established portal layout. Shared card, form-control, and button styles use light slate borders and surfaces, soft corners, consistent focus rings, and existing typography. They are applied to the newer workflow, evidence history, unlock form, and map. Assessment details progressively disclose the source requirement, observed values, and rationale. Report export remains Markdown and now includes source pages and assessment rationale.

## Verification and preservation

| Check | Result |
| --- | --- |
| Full PostgreSQL backend suite | 123 passed |
| Backend live-photo acceptance | 3 passed |
| PostgreSQL migration round trip and downgrade guard | Passed on disposable database |
| AI suite | 194 passed |
| OCR suite including real Paddle models | 185 passed |
| Frontend | 8 passed, including CSS build and location tests |
| Chrome officer workflow | 6 passed, including live tablet login and locking |
| TypeScript and production build | Passed. Existing Vite large-chunk warning. |
| Gazette version plus real OCR-to-lock workflow | Passed through loopback proxy, including evidence archive, officer edit, citation-bearing assessment, decision, acknowledgment, lock, audit and stored files |
| Interactive map and outage behavior | Passed with real tiles on desktop and tablet |

The live dossier's workflow and stored detail matched before and after once the new read-only provenance projection was excluded. SHA-256 matched for both evidence images. The live stack restarted without reinitialization, reseeding, migration or legal activation. The named dossier was read-only during engineering verification. The disposable test cluster was stopped. The original PDF folder, backup checkout, existing historical assessments and audit records were preserved. The original coffee fixture temporarily disappeared from the working tree. Its restoration matched the Phase 7 recorded hash exactly.

The beginning and final Git statuses and index comparison are in `.phase7/phase9/`. Branch `main`, HEAD and index stayed intact. No commits, staging or pushes. Changes include the Gazette catalogue and evaluator, ruleset selection/readiness, workflow provenance and report rendering, portal styling and Map View, OCR merge filter, regression suites, and the benchmark and source inventory. No executable files or migrations were removed.

## Manual acceptance

1. Sign in at `http://127.0.0.1:8780` and open `INS-20261129-2KEF8E`. Verify original evidence, expanded OCR provenance and the assigned officer controls. The live ruleset label should remain the existing version.
2. Select **Edit Declarations**, correct a value against the image, and save. Verify the previous OCR value and new audited revision. If a previous assessment exists, confirm it becomes stale and reassessment is available.
3. Select **Assess Compliance** or **Reassess Compliance** explicitly. Review findings and record a separate decision. Give a reason when it differs from the assessment. Enter an explanation for Other.
4. If required, acknowledge the exact Inconclusive assessment and lock. Verify the current decision, lock, audit timeline, and report export.
5. Create a disposable synthetic inspection, with permission to capture its test location. Upload an original synthetic label and run extraction. Verify source overlays, scores and values and repeat the review-to-lock flow.
6. Use a disposable demo with `--online-map` and a genuine stored synthetic location to verify tiles, zoom, pan, marker links and attribution. Test offline with the flag omitted. To review the new Gazette findings, use the separately configured disposable database and confirm the active version includes `PCR Gazette review v1`.

### Changed files

- Backend runtime: `app/legal/gazette_review.json`, `app/services/gazette_review.py`, `app/services/legal_ruleset.py`, `app/services/workflow.py`, `app/services/report_service.py`, `app/api/routes/workflow.py`, and `app/main.py` under `apps/backend/`.
- Frontend runtime: `src/index.css` and `src/pages/officer/{DeclarationReview,InspectionDetail,UnlockDossier,Map}.tsx` under `apps/frontend/`.
- OCR: `services/ai-ocr/ocr_service/app/enhance.py`.
- Tests and tooling: backend `tests/test_gazette_review.py`, OCR `tests/test_enhanced_ocr.py`, frontend `tests/officerWorkflow.test.mjs`, `scripts/verification/{benchmark_package_ocr,local_demo_smoke}.py`, and `tests/fixtures/ocr/labels.json`. Chrome and PostgreSQL run logs are stored with the verification artifacts.
- Documentation: this report and `docs/legal/PHASE_9_SOURCE_INVENTORY.json`.

Desktop and tablet screenshots include `map-*.png`, `assessment-*.png`, `review-*.png`, `dashboard-*.png`, `dossiers-*.png`, `inspection-*.png`, and `analytics-*.png` under `.phase7/phase9/`. They use the disposable database rather than the owner's dossier.
