# Shadow evidence pilot

## Verified synthetic pilot

The harness created disposable PostgreSQL, applied the existing migrations, loaded the accepted parent corpus into an isolated store and seeded two officer accounts. It used the existing dossier API for image upload, analysis persistence and a saved manual declaration. The fixture uses a synthetic AI response through the normal extraction-persistence boundary. All nine image roles passed hash-backed provenance checks: BACK, BARCODE, EVIDENCE, FRONT, LABEL, MRP, OTHER, QR and SIDE. The label used the shared synthetic fixture and the other eight roles used separately generated synthetic PNGs. This tests transport and evidence binding by role.

The ordinary assessment was `INCONCLUSIVE`. The test supplied differing OCR and saved officer product names. The shadow response showed `CONTRADICTORY_OBSERVATION` while the candidate stayed blocked by quarantine. Over HTTP, 43 obligation records and 12 exemption records resolved. Status totals were 52 `BLOCKED_BY_QUARANTINE`, two `LEGAL_REVIEW_REQUIRED` and one `HISTORICAL_VERSION`. Actor, source and evidence dependencies remain visible in the candidate and exemption matrices. The five snapshot matches cover partial package declaration observations. All other pathways retain their adapter, measurement, authority or source dependencies.

Exact sorted-row digests from `inspections`, `inspection_assessments`, `officer_decisions`, `audit_logs`, `declaration_revisions`, `inspection_images`, `ocr_results`, `violations`, `remediation_assessments` and `legal_ruleset` matched before and after the shadow exercises. All nine uploaded files also matched byte for byte. The inspection row comparison includes dossier lock state. Each officer could read their own fixture, and cross-officer access was denied.

## Matched SHA-256 digests from the final run

| Table | Shared before/after digest |
| --- | --- |
| `inspections` | `89581fb27de2b03f189ac3ae5e5ecc67e0a484f27070932d750b58136cb7ff48` |
| `inspection_assessments` | `899f2bb3c70a22d0291d4b788951c7d4117a1f9f5b2e0fe83b600655cd1cfb0a` |
| `officer_decisions` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `audit_logs` | `d79a65fe6962bc57a6191d2b1dba7e86f06d60fd30e524cc60eee770f84a43f4` |
| `declaration_revisions` | `823df3f102d4d63a29879f1b53878c4df471abc950633000746f7dbfedb4e386` |
| `inspection_images` | `fafe72892caee326859c6cde25e1aa39a9d59ddfdc7a9d3ec00fa326dea7ffc1` |
| `ocr_results` | `9a47de42522e62ba7c97fba89c9e8a11f91c37b8ae687fe865acbd92486162c8` |
| `violations` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `remediation_assessments` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `legal_ruleset` | `b3511f81e64da4357f1047b443e854bdc4b6025411279ea910084c61dcc41e39` |

Label photograph SHA-256 `40390a1b01ec5d27a4953c2a6fa06bd21bf7605a3d49660133dfc7f06c1a7e40`. Each other upload also matched its own original digest.

## Evidence unavailable

No eligible permissioned dossier or separately adjudicated holdout was available. Real capture quality, OCR extraction accuracy, and substantive candidate-specific measurements, certificates, registration, transactions, listing captures, authority and exemption evidence remain unverified at pilot scale. Any correspondence with an ordinary assessment carries no legal approval.

[Reproducible isolated pilot](../../../scripts/verification/phase11/run.sh)
