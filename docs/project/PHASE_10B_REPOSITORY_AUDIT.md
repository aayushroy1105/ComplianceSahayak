# Phase 10B removal and retention inventory

The [architecture diagram](PHASE_10_CODEBASE_AUDIT.md#intended-architecture)
still describes the platform. The intended path is the Officer Portal through
the authenticated FastAPI inspection API, AI extraction and PaddleOCR for
recognition, PostgreSQL for revision and audit history, and the active
backend legal version for assessments. Reports use the dossier API. Leaflet
uses the scoped locations API and bundled India geometry.

## Files removed from executable source

Each file below was checked by export name and path against frontend imports,
routes, tests, and package entry points. The exact historical content is kept
under `docs/project/archive/frontend-prototypes/unused-api-types/` as text.

| Original file | Archived filename | Reason |
| --- | --- | --- |
| apps/frontend/src/api/reports.ts | api-reports.ts.txt | Unreferenced wrapper. Dossier exports through its existing authenticated report endpoint. |
| apps/frontend/src/api/analytics.ts | api-analytics.ts.txt | Unreferenced wrapper. Active dashboards use inspection summaries. |
| apps/frontend/src/api/manufacturers.ts | api-manufacturers.ts.txt | Unreferenced wrapper. The server endpoints retain external and test callers. |
| apps/frontend/src/types/auth.ts | types-auth.ts.txt | Unreferenced lower-case role alias. API types own current role values. |
| apps/frontend/src/types/common.ts | types-common.ts.txt | Unreferenced status aliases. The route API types remain authoritative. |
| apps/frontend/src/types/index.ts | types-index.ts.txt | Unreferenced barrel for the two retired type modules. |

## Retained surfaces

| Paths or subsystem | Reason |
| --- | --- |
| apps/frontend/src/App.tsx, pages, components and active API wrappers | Registered routes and shared portal controls. Existing map and dossier rendering exercised in Chrome. |
| apps/frontend/public and existing image assets | Browser/static compatibility and historical assets. No public file removed based only on lack of a TypeScript import. |
| apps/backend/app/api/routes | Officer routes, notice/report/export and authorized data projections. Legacy analyze and review-status compatibility remain tested. |
| apps/backend/app/models, alembic and persistence services | Required by PostgreSQL, audit, evidence snapshots and migration history. |
| apps/backend/app/legal/gazette_review_v2.json and version service | Prior Gazette version can still be assessed on a database explicitly using it. v2 and v3 use one evaluator and immutable source snapshots. |
| Live evaluation in apps/backend/app/services/workflow.py | Still selected by the live active version. Removing it would disable live assessment. |
| services/ai-ocr/ai/services/extraction and package classifiers | Core execution path. Compact tax exclusion added to the shared product name gate. |
| services/ai-ocr/ai/services/{applicability,rules,rag} and legal corpus | Used by the existing analyze API. No external consumer inventory demonstrates they can be removed. |
| services/ai-ocr/ocr_service/app and legacy setting | Core OCR service and supported mode. Legacy and enhanced recognition show different error profiles on the foil image. |
| scripts/deployment, scripts/verification, staging.env.example and deployment docs | Active local demo, staging probes, evidence export/restore and test runbooks. |
| scripts/legacy and prior prototype archives | Historical evidence, scripts and provenance preserved outside active paths. The foil crop now has a benchmark reference. |
| Package manifests, lockfiles, requirements and configuration | Build/test/runtime dependencies retained. No dependency removal justified by the observed import and feature audit. |
| Tests, PDF originals and source inventories | Required coverage, validation and provenance. |

The audit walked all major repository areas and traced concrete removals.
It did not prove every Python callback, optional route, script, environment
variable or external client obsolete. Public deprecation requires downstream
caller evidence. No stored records, migrations, originals or backups changed.
