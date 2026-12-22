# Real dossier evidence integration

The shadow handler reads the authorized dossier and current declaration revision. Incoming shadow requests supply no evidence paths, uploader IDs, digests, or verifier claims. The adapter checks the original file type, byte length and SHA-256 against the persisted source. It rejects symlink leaves and nonregular files, bounds each read by the existing upload limit, and flags a truncated inventory above 32 images.

| Evidence | Supported boundary |
| --- | --- |
| Original photos | Active persisted uploads. Independently checked original bytes, source ID and uploader metadata. The image type is a surface hint. |
| OCR declarations | The saved extraction must match the current evidence revision and image manifest. A positive extraction needs an intact source image. Non-detection creates no absence assertion. Extraction-time input hashes are not recorded. |
| Officer statements | Keep saved values separate from OCR. The recorded revision actor is not necessarily the author of a carried-forward override. Existing overrides provide no image digest or completed item-level attestation. |
| Measurement and calibration | Existing typed contracts only. Signed and calibrated capture and instrument details need a trusted source. |
| Registration and transactions | Typed contracts only. Authenticated authoritative records, retention and identity reconciliation remain missing. |
| E-commerce listing | The two Phase 9 listing profiles read recorded listing observations. Listing evidence provides no delivered-package declaration proof. |
| Actor identity | Scoped text observations alone cannot authenticate an entity or actor role. |
| Jurisdiction and exemption | Typed observations can represent assertions. No attested local authority or exemption decision is supplied by the current API. |

Result provenance binds dossier, product/package, image ID, scope, evidence and declaration revisions, original digest, source citation and timing labels. Submitted dates are request context. Snapshot event dates and existing manual flags are recorded assertions, with integrity and typed role checks, and do not confer independent verification. Comparisons are case- and whitespace-normalized literal text only. They leave the quarantine/source state intact. After I/O the handler rechecks assignment and dossier generation, evidence and declaration revisions before returning. OCR/image and legal-source failures suppress the corresponding observations.
