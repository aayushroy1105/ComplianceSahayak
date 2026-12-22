# Phase 10 engineering report

29 November 2026

The Officer Portal now displays a geographic map of India in its normal offline demo configuration. The mixed-price extraction fix and map are deployed at http://127.0.0.1:8780. The Gazette review catalogue passed disposable activation and workflow tests. Final legal acceptance and independent real-world OCR evaluation remain open.

## Geographic inspection map

The previous fallback removed the Leaflet view when online tiles were disabled or unavailable. Leaflet now starts at India bounds and renders bundled Natural Earth geographic polygons, Indian state boundary lines, and the authorized inspection locations. Source attribution is visible. The local boundaries are approximate and carry no legal jurisdiction determination. Optional OpenStreetMap tiles render above this base. Partial tile failures leave working tiles visible. A total tile failure keeps the vector map and offers a retry.

Recorded coordinates drive all individual marker positions. At lower zoom, nearby locations group into count markers. Zoom splits nearby locations, while an exact-coordinate group exposes links to every dossier at that point. Colors distinguish current compliant, non-compliant and inconclusive system assessments from pending or historical cases. Popups include identifier, product, manufacturer, India-local inspection date, system assessment, officer decision and dossier link. Existing authorization and coordinate validation apply. The map fetches all existing pages, refreshes every 30 seconds and on returning to the window, and filters by assessment. Invalid or missing locations produce no markers.

Chrome exercised stored synthetic records at Delhi, Mumbai, Bengaluru, Kolkata and Chennai at 1440 × 960 and 1024 × 768. Checks covered overlapping coordinates, marker links, pan, zoom, filter, and reflection of a newly created record without navigation. Offline mode made zero tile requests. A separate run received real OpenStreetMap tiles, tolerated a single failed tile, and retained the geographic base when all tiles were blocked. Retry restored the online layer. The owner demo uses the offline geographic map.

## OCR architecture and measured improvement

The deployed recognition path retains PaddleOCR detection, recognition, orientation and the coordinate-preserving OpenCV pipeline. It uses multi-scale full image recognition, bounded tiling and focused regions, sharpening/contrast variants, dot-matrix recovery and rotated edge strips. The legacy configuration is still supported. Current evidence depends on invertible geometry. A non-invertible document warp would require validated back-projection prior to adoption. We kept the existing models and did not enable new multilingual, curved-text, deskew or perspective methods without comparative evidence.

AI extraction constructs a spatial document per image, associates headings and candidates, validates formats by field, and arbitrates competing readings with abstention. Date roles, entities, contact details and country of origin use independent parsers. Normalized quantity keeps its unit, and the product title feeds classification. The backend stores source text, normalized values, bounding boxes, scores, review state and image associations in versioned OCR snapshots. Officer edits remain separate.

A specific failure occurred when Paddle recognized a unit price and a following MRP on one line. The parser discarded the line because the unit label came first. It now starts at an explicit total-price label when a unit-price clause is present, keeps the value suffix to reject per-unit amounts, and disables currency-only fallback for that mixed line. Added negative cases assert that an ambiguous or per-unit amount cannot become a total. Original image bytes are unchanged.

The [mixed-price benchmark](../../scripts/verification/benchmark_mixed_prices.py) uses 12 independently specified label texts and price targets across 12 synthetic package contexts. The capture rotates, shrinks, skews, fades or blurs selected labels and runs actual Paddle recognition. Old and new parsers use the same captures so parser accuracy is isolated from recognition.

| Recognizer and price parser | CER | WER | Exact price/abstention | Exact total recall | False positives | Mean OCR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy OCR and prior parser | 0% | 0% | 8/12 | 3/7 | 0/5 | 1.34 s |
| Enhanced OCR and prior parser | 0% | 0% | 8/12 | 3/7 | 0/5 | 1.62 s |
| Enhanced OCR and updated parser | 0% | 0% | 12/12 | 7/7 | 0/5 | 1.62 s |

The diagnostic results identify field association as the failure for these cases. They do not support a general OCR speed or recognition improvement. The Phase 9 synthetic eight-correct-fields-per-label benchmark still supplies field, date and conditional confidence metrics. This phase adds no independently annotated real-product set. All-field confusion, calibration, quantity and date accuracy on real packages, multilingual performance, and false extraction outside the tested price cases remain unresolved. A defensible production estimate needs held-out photographed packages across scripts, packaging contexts and capture conditions, with independent labels and documented adjudication.

## Legal reconstruction and reasoning

The [source inventory](../legal/PHASE_10_SOURCE_INVENTORY.json) and [coverage matrix](../legal/PHASE_10_COVERAGE.md) record 41 PDFs and 196 original PDF pages, including 126 OCR pages. All files were rehashed against the archived captures. Direct visual checks of principal pages 41–45 established the original scope, declaration language and later subjects requiring consolidation. The [principal excerpts](../legal/PHASE_10_PRINCIPAL_RULES_EXCERPTS.json) are source references and do not supply live findings.

The [Gazette catalogue](../../apps/backend/app/legal/gazette_review.json) now has 11 source-cited review provisions. New G.S.R. 722(E) entries cover the grouped-package unit-price proviso from 1 January 2024 and the warranty-service and electronics manufacturing-date provisos from 1 April 2024, all from PDF page 4. The review also retains verified QR, import-stage, cosmetic, garment and e-commerce provisions. Its output records Gazette identity, PDF page, document hash, publication and commencement dates, exact requirement, scope questions and observed evidence. Date filtering and supersession, domestic import exclusions, and insufficient evidence are tested. The revised version was activated only in a disposable database.

**Consolidation is incomplete.** Whole-document OCR and an excerpt review are insufficient to establish all currently effective law. Applicability, amendments, corrigenda, exceptions, commodity-specific cross-law effects, and binding versus advisory status remain to be independently reviewed before the source set can replace the live evaluator. The candidate returns Inconclusive when legal or evidence coverage remains unresolved. It does not claim tested compliant/non-compliant determinations for the complete law. The live active version and historical assessment rows were preserved. The coverage document describes the controlled promotion procedure.

## Audit and interface

The [codebase audit and architecture diagram](PHASE_10_CODEBASE_AUDIT.md) cover normal entry points, data flow, compatibility and retained dependencies. The four confirmed obsolete frontend files are archived as text, with prior working content preserved. The original dashboard, intake, dossier, declaration, decision, audit, analytics and report export layout remains in use. The map, controls, popups and location cards use the established portal palette, rounded surfaces and shared controls. Chrome captured desktop and tablet verification for the principal screens and the review/report workflow.

## Verification and preservation

| Suite or workflow | Result |
| --- | --- |
| Backend on disposable PostgreSQL | 126 passed |
| Live-photo backend acceptance | 3 passed |
| Migration round trip and downgrade guard | Passed on disposable database |
| AI extraction and classification | 195 passed |
| OCR including live Paddle models | 185 passed |
| Frontend tests | 8 passed |
| Chrome officer workflows | 6 passed |
| TypeScript and production build | Passed, with the existing Vite chunk-size warning |
| Gazette v2 same-origin live OCR-to-lock smoke | Passed. Verified upload, OCR, archive, officer correction, assessment, decision, acknowledgment, lock and stored report. |
| Visual and functional India-map browser checks | Passed on desktop and tablet with offline vectors and real online tiles |
| Live owner demo | Restarted in place. Six health checks passed. Original dossier, active version, workflow, audit and both evidence hashes matched. |

A private read-only PostgreSQL dump and evidence tar were captured locally before the work. The dump archive catalogue was readable and both backup hashes were checked. This was an online database snapshot plus separate evidence copy. No atomic cross-store restore exercise was performed against the live state. The live database was never reset, reseeded, migrated or activated. The Rules originals and recovery checkout were left in place. Disposable services were stopped.

## Files and Git

Added local geographic assets and license notes, an annotated OCR/MRP benchmark and runner, and the source inventory, principal excerpts, coverage matrix, audit and this report. Updated Map View, shared styles, Chrome map expectations, demo runbook, MRP parser and regression tests, and the Gazette data and review service. Moved App.css, OfficerReports.tsx, ComplianceRules.tsx and its patch to the documented historical archive. No database migration was added.

The starting and final Git status are in the ignored Phase 10 artifact directory. Branch main, HEAD and index checksum matched. No staging, commits or pushes occurred. Older Phase 7 moves and uncommitted work remain in the working tree.

## Manual acceptance

1. Open http://127.0.0.1:8780 and sign in as Demonstration Officer 1. Open Map View. India should render without the online flag. Select the recorded marker and verify dossier link, date, manufacturer source, assessment and decision. Pan, zoom and try the status filter.
2. Open INS-20261129-2KEF8E. Inspect original evidence and OCR provenance. Try Edit Declarations, cancel, then save only an intentionally verified correction. Check the new revision and audit event. Refreshing or saving should not automatically assess.
3. Create a separate synthetic inspection with a synthetic photo and a recorded location when available. Review prices, units, dates and source regions. Correct a value, run assessment explicitly, and record a separate officer decision. Provide a written explanation for Other. Check acknowledgment before locking an inconclusive assessment.
4. Export the dossier report and confirm the officer decision, assessment, revision and audit references. Open the dashboard and map. A record with valid coordinates appears automatically. A location-free record does not create a marker.
5. For testing Gazette v2 or OpenStreetMap, use the disposable demo. Activate only against the disposable backend's explicit connection settings. Follow the deployment runbook for the online flag and use synthetic coordinates. Verify the archived case remains in history after reassessment or lock.
