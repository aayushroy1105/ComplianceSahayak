# Verification results

| Scope | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Backend on disposable PostgreSQL | 333 | 0 | 0 |
| Frontend/browser regressions | 33 | 0 | 0 |
| HTTPS browser regression | 1 | 0 | 0 |
| AI, including Phase 11 dataset contracts | 201 | 0 | 0 |
| OCR | 184 | 0 | 1 |

The skipped live PaddleOCR smoke case is gated by `RUN_PADDLE_SMOKE=1`. The independent real benchmark remains `NOT_ESTIMATED` because the permissioned adjudicated holdout is empty.

Disposable migration downgrade and re-upgrade verified session-table removal and recreation and preservation of the accepted corpus. Release replay, shadow evidence and authorization regressions ran with isolated stores. Existing backend coverage includes assessment, officer decisions and locks. The two-worker HTTP pilot independently checked authorization, failures and read-only invariants. See the [pilot](REAL_EVIDENCE_PILOT_REPORT.md) and [load results](LOAD_AND_RELIABILITY_REPORT.md).

Backend reported 265 warnings involving pytest collection, deprecated HTTPX per-request cookies and `datetime.utcnow()`. AI reported three dependency warnings for Starlette/HTTPX, AnyIO and Chroma. OCR reported eight warnings involving Starlette/HTTPX, AnyIO, ccache availability and PaddleOCR method deprecation. No Phase 11 source warning appeared in the recorded suites.
