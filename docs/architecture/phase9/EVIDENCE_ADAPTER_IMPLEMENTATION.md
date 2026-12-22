# Evidence adapter implementation

The HTTP adapter trusts only the existing remediation snapshot reader. That reader hashes the stored snapshot, validates linked corpus pins and checks source image hashes, active image set, declaration/evidence revision, dossier generation and supersession. The adapter retains the source hash for each compatible observation key. It accepts verified PACKAGE observations for P6-DUTY-003, 004 and 013. It accepts verified LISTING observations for 014 and 015. The other 38 candidates have no verified HTTP field adapter yet. A LISTING record is never matched as PACKAGE evidence.

The typed Python adapter checks trusted input envelopes against the requested dossier, product, package, revision, surface, event date and basis, actor and jurisdiction. The existing evidence contract requires an aware observation time, verified source hash and verifier. A listing also needs listing/seller identity and the matching Indian civil date. The caller provides the file-reader boundary.

| Typed kind | Technical behavior |
| --- | --- |
| Package photo and officer observation | Typed fact linked to the original verified source, narrowed by requested surface. |
| OCR | Typed observation with artifact and upstream image hashes. OCR false for non-detection is rejected by the Phase 8 model. |
| Physical measurement and calibration | Numeric quantity, unit, instrument identity, matching calibration reference and validity interval. A photo cannot substitute. |
| Registration, transaction and actor identity | Typed observed facts with bound original records, verified by caller-owned evidence repositories. |
| Listing capture | Bound listing/seller, observation date, event, surface and source. |
| Jurisdiction and exemption | Bound verified observations. Missing, conflicting or verified evidence records never grant or deny an exemption. |

No file-format-specific document parser, verified registry integration, calibrated apparatus ingestion or real OCR promotion path was introduced. Such sources can be exercised through the typed trust boundary with synthetic fixtures. Detailed authenticity, chain of custody and correct interpretation remain responsibilities of future trusted adapters and qualified reviewers.
