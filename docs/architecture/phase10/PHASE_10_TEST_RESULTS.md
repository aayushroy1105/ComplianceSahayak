# Phase 10 test results

| Suite | Result |
| --- | --- |
| Full backend, disposable PostgreSQL | 333 passed, 0 failed, 0 skipped. |
| Frontend and Chromium | 33 passed, 0 failed, 0 skipped. Uses the unchanged built frontend. |
| Independent HTTPS account sessions | 1 passed, 0 failed, 0 skipped. |
| AI | 198 passed, 0 failed, 0 skipped. |
| OCR | 184 passed, 0 failed, 1 skipped. The opt-in real PaddleOCR smoke was not enabled. |
| Migration rollback and corpus replay | Passed on disposable targets. Existing upgrade, downgrade, replay and immutability checks ran. |
| Shadow socket and failure exercise | Passed paced, overload and fault verification. Overload correctly rejected 80/100 requests. |

Existing Phase 9 per-candidate and per-exemption tests reran. Synthetic below/equal/above observations, missing facts, conflicting values, recorded surviving duties and historical distinctions were exercised. No statutory threshold was implemented. Backend tests reported 265 warnings. AI reported three warnings and OCR eight from existing dependencies/test surfaces.

The first socket harness attempts failed because the multipart fixture used the wrong field and then assumed the synthetic extractor already returned a product-name declaration. Those test fixtures were corrected. Final socket tests ran against a fresh isolated database and server. No acceptance artifact uses live app data.

[Latency and fault details](SHADOW_HTTP_LOAD_TEST_REPORT.md) · [Before/after invariants](SHADOW_VS_EXISTING_ASSESSMENT_REPORT.md)
