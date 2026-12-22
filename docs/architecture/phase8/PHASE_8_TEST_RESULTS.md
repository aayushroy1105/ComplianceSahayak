# Phase 8 test results

| Verification | Result |
| --- | --- |
| Backend pytest, fresh PostgreSQL cluster | 248 passed, 0 failed, 0 skipped, 263 warnings. Includes ten new synthetic Phase 8 tests. |
| Existing suites before adding the Phase 8 module | 238 passed, 0 failed, 0 skipped, 263 warnings. |
| Frontend unit and Chromium workflows | 33 passed, 0 failed, 0 skipped. Isolated app and disposable officers. |
| HTTPS multi-host authentication | 1 passed, 0 failed, 0 skipped. Loopback TLS and disposable accounts. |
| Frontend typecheck, lint and production build | Passed. Three lint warnings and existing Vite chunk-size warning. |
| AI tests | 197 passed, 0 failed, 0 skipped, 3 warnings. |
| OCR tests | 184 passed, 0 failed, 1 skipped, 8 warnings. |
| Migration and rollback | Disposable installation to current head and auth-session downgrade/re-upgrade succeeded. Accepted corpus remained present. Phase 8 adds no migration. |
| Existing corpus import replay, immutable rows and transaction rollback | Passed in disposable marker databases and stores. Replayed accepted Pass 1.1 data only. |
| Pass 7.2.2 integrity | Exact ZIP inventory and 28 payload checks passed. Reconciled 43 candidate IDs across CSV and JSON against the research release. |

The new tests cover exact release pinning, historical effective boundaries, ambiguous overlap, publication visibility, source and amendment integrity, missing or stale evidence, contradiction, OCR non-detection, calibration, exemption evidence, jurisdiction, approval references, quarantines, duplicate versions and concurrent read-only preparation. Stale/foreign bindings deny readiness. Existing backend suites cover concurrent persisted assessments and lock/unlock, authenticated roles, case assignment, officer decisions and actual PostgreSQL rollback.

The new test module initially failed collection because the registry module had not been introduced. Final verification passed. The 263 backend warnings were also present on the baseline, including httpx per-request cookie deprecations and the test-router collection warning. AI/OCR warnings are in the pre-existing extraction dependencies and test surfaces.

The optional real PaddleOCR smoke was skipped because its opt-in and approved populated model cache were not provided to the test copy. Tests did not exercise new production adapters, real legal approval signatures, live PostgreSQL or the live demo. The browser TLS test used isolated hostnames and a local test certificate. Phase 8 changed no frontend files or CSS.
