# Phase 9 test results

| Suite | Result |
| --- | --- |
| Full backend on disposable PostgreSQL, with shadow and remediation enabled | 331 passed, 0 failed, 0 skipped. Includes 83 new cases. |
| Frontend unit and browser workflows against disposable infrastructure | 33 passed, 0 failed, 0 skipped. |
| HTTPS two-host session isolation | 1 passed, 0 failed, 0 skipped. |
| AI pytest | 197 passed, 0 failed, 0 skipped. |
| OCR pytest | 184 passed, 0 failed, 1 skipped. |
| Disposable migration/rollback and sealed corpus duplicate import/replay | Passed existing migration downgrade/re-upgrade and immutable corpus/rollback checks. No new migration. |

The backend includes individual coverage for all 43 candidate records, all 12 exemption records and source/decision blockers. Synthetic tests cover version and event selection, all evidence kinds, corrupted sources and artifacts, conflict, scope mismatches, stale revisions, calibration, quarantines, repeated evaluations and concurrent evaluation in separate in-memory invocations. A disposable PostgreSQL integration test exercises actual parent source/provision binding, a real persisted synthetic remediation snapshot, duplicate requests, stale snapshots, cross-dossier and cross-officer controls, and unchanged counts for existing histories. Concurrent HTTP shadow requests were not separately load tested. Existing backend concurrency tests exercised persisted assessments and dossier locks.

The 12 exemption tests use independent record integrity/eligibility metadata checks and synthetic below/equal/above observations. They verify non-determination for positive or negative data, contradiction or missing facts. No actual legal threshold predicate ran.

The backend reported 265 warnings, chiefly existing httpx per-request cookie deprecations and pytest collection warnings. The suite added two instances of the existing httpx warning pattern while exercising authorization. AI reported three warnings and OCR reported eight. The only final skip was the gated real PaddleOCR smoke (`RUN_PADDLE_SMOKE=1` and model cache were not supplied). The initial red test found the shadow module absent. A subsequent non-disposable collection attempt was denied at socket connect by the sandbox, before a connection was established. Tests then ran on the documented disposable environments. The browser regressions used the unchanged frontend source output from the isolated Phase 8 build.
