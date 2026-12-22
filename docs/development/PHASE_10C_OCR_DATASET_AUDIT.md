# Phase 10C OCR dataset audit

Scope covers repository package images, label manifests, synthetic
generators, stored captures and OCR benchmark reports. Demo inspection
evidence was used only for preservation verification. It has no permissioned,
blinded annotation package for this evaluation.

| Corpus | Independent units and observations | Use |
| --- | --- | --- |
| Foil blister crop | 1 photographed crop, 1 physical package, 1 reviewer, 4 readable ground-truth fields and 5 outside the crop | Diagnostic. Previously used by the OCR regression. Exclude this design and duplicates from holdout. |
| Coffee label smoke | 1 synthetic label fixture with a fixed image | OCR, extraction and dossier integration. |
| Phase 9 rendered label | 1 synthetic transcript, 5 correlated conditions, 45 labelled slots and 10 tagged date observations | Recognition and extraction comparison. All variants represent one design. |
| Mixed price labels | 12 synthetic contexts, 7 MRP positives and 5 expected abstentions per recognizer | Targeted extraction and MRP confusion diagnostic. |
| OCR/AI tests and stored traces | Generated images, mocked recognizer output and known regression snippets | Geometry, API and parser regression. Trace reuse precludes holdout status. |
| Independent holdout | 0 packages, 0 images, 0 adjudicated declarations, 0 independently reviewed categories | Accuracy and calibration blocked. |

Historical blobs at `SIH_AI/ai/temp_crop.jpg` and
`SIH_AI/sample_package.jpg` exactly duplicate current
`tests/fixtures/ocr/foil-blister-crop.jpg` and `tests/fixtures/sample_package.jpg`
respectively by SHA-256. The current files are distinct. Frontend branding
and browser-upload dummies are outside the OCR benchmark. Augmented
conditions and multiple photos of the same pack do not increase the
independent package count.

The foil manifest maps four readable fields to one crop. Manufacturer,
importer, product name, origin and consumer care are outside that crop. The
readable fields are net quantity, MRP, manufacture date and expiry date.
There is no evidence to label the other fields absent on the package.
No blind adjudication record or product-level independent split exists.

Current diagnostic results are in [OCR results](PHASE_10C_OCR_RESULTS.md).
