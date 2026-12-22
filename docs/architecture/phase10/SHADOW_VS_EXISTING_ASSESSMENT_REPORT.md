# Shadow and ordinary assessment comparison

A disposable officer created a dossier using the existing HTTP API and attached the synthetic package image. The existing extraction service saved a deterministic, source-linked fixture with an OCR block and declaration. An officer declaration edit deliberately disagreed. The ordinary assessment ran through the existing endpoint before the before-and-after comparison. No final officer decision was created.

| Signal | Observed |
| --- | --- |
| Submitted synthetic package | SHA-256 40390a1b01ec5d27a4953c2a6fa06bd21bf7605a3d49660133dfc7f06c1a7e40. Original verified on read. |
| OCR extraction and declaration | Synthetic OCR product. Present in persisted extraction, linked to the image. |
| Saved officer declaration | Synthetic officer product. Kept separately with revision provenance. |
| Existing assessment | INCONCLUSIVE. Its official record predates shadow execution. |
| Shadow candidate P6-DUTY-003 | BLOCKED_BY_QUARANTINE. Diagnostic CONTRADICTORY_OBSERVATION preserved both claims. |
| Missing or unsafe inputs | No authoritative event, calibrated measurements, registration, transaction, listing or exemption evidence was provided. Simulated corrupt original suppressed OCR. Missing corpus suppressed all matched diagnostics for that evaluation. |

The existing photographed foil crop remains a prior single-image diagnosis outside this socket acceptance. No permissioned real dossier was supplied and no independent real-world OCR or legal-accuracy conclusion was drawn.

## Before-and-after database verification

Full row serializations matched across inspections, assessment history, officer decisions, audit trail, declaration revisions, image metadata, original OCR results, violations, remediation snapshots and the active ruleset in the disposable database. The workflow API response also matched before and after the request burst. Both before/after officer decision and violation tables were empty.

| Disposable table | Matching SHA-256 before and after |
| --- | --- |
| inspections, including dossier lock state | cfe8ae0ffb22f464eead773cb2c9c764f88214d86071fd7960d9a77572685c05 |
| inspection_assessments | a7443ff1dfaf58eb21873aba3c673b1c53f7187ae5f039fdf2e37990157f6dcc |
| audit_logs | 97718a3ceb79058a5a8652385d286cb1243d69cd062320ab06a2e8c80a9ce097 |
| declaration_revisions | 7e46ec859ac0ea78a6cb123dcf91045ad36cb22870e8b1ad3a95ea675274ce35 |
| inspection_images | 55ba5df05149dfa5221b127a244636151a58739c265e13fa5b908bc11f9b06e2 |
| ocr_results | d4ee2d1fc3a229625821cfe05e826363aa7fb708bfaa39fecc97b844b94694bf |
| legal_ruleset | b3511f81e64da4357f1047b443e854bdc4b6025411279ea910084c61dcc41e39 |
| officer_decisions, violations, remediation_assessments | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 |
