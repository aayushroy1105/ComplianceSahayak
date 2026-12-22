# Codebase audit

## Intended architecture

```mermaid
flowchart LR
  Officer --> Portal[React Officer Portal]
  Portal --> Map[Leaflet and local India vectors]
  Portal --> Proxy[Local same-origin proxy]
  Proxy --> API[FastAPI inspection API]
  API --> DB[(PostgreSQL dossiers and revisions)]
  API --> Evidence[Private original evidence]
  API --> AI[AI extraction and classification]
  AI --> OCR[PaddleOCR service]
  API --> Rules[Active versioned assessment]
  Rules --> DB
  API --> Report[Dossier Markdown report]
```

| Area | Active entry points and dependencies | Audit disposition |
| --- | --- | --- |
| Frontend routes and API | App.tsx, React and React Router, authenticated API client, dashboard, intake, dossier, history, analytics, map | Report export is on the dossier route. Removed dormant prototypes from the compile tree. Shared portal styles are loaded by index.css. |
| Mapping | Leaflet/React Leaflet, local Natural Earth, optional OSM, scoped locations API | One map component and one marker grouping path. Optional tiles layer over the same geometry. No geocoding service or key. |
| Backend APIs and models | FastAPI, SQLAlchemy, PostgreSQL, dependency-injected sessions and authorization | Keep normal API and compatibility routes. Legacy analyze and review-status paths still have tests and documented consumers. |
| Persistence and migration | Alembic chain, evidence manifests, declaration revisions, assessment/decision/audit models | Keep all migrations, stored values, original evidence, and historical rule version references. |
| OCR | Persistent Paddle detector, recognition and orientation models, OpenCV geometry and enhanced recovery | Enhanced path is intended for the demo. The legacy setting still has documented compatibility, benchmark value and lower measured timing in the narrow benchmark. UVDoc is disabled for evidence-path recognition because coordinates cannot be reliably inverted. |
| Extraction | AI extraction API, structured OCR document, field parsers, normalized candidates and arbitration | One active package extraction engine. Currency-only fallback has bounded context. Mixed-price lines require explicit total price labeling. Preserve parser tests and source-image traceability. |
| Legal | Backend ruleset selector and persisted assessment | The previous legal version is live. The hash-versioned Gazette subset runs on disposable state. Keep the prior version while its replacement remains incomplete. |
| AI legacy reasoning | Analyze route, legal corpus, catalogue, rules, applicability, Chroma index/retrieval | Still imported by the analyze API and exercised by tests. Current dossier extraction and assessment do not invoke this evaluator. Remove only after a separately verified consumer/deprecation review. |
| Reporting | Backend dossier workflow summary and Markdown renderer | Current and historical outcomes remain separate. Stored reports and authorized export stay intact. |
| Scripts and deployment | Demo controller/proxy, offline OCR cache, staging probes, smoke, restore checks | Keep active lifecycle scripts. Move no private state. Archived local utilities have no runtime role. |
| Tests and fixtures | Service suites, PostgreSQL integration, Chrome, OCR fixtures, smoke and benchmark scripts | Keep compatibility tests because they establish what is still supported. |
| Configuration and dependencies | Vite and Tailwind build, Python requirements and per-service venv, environment samples | The audit identified no dependency with enough evidence for safe removal. Import checks alone cannot prove runtime extras or wheel dependencies unused. |
| Documentation | Runbooks, developer tests, rules inventory, architecture contract and dated project reports | Updated the active runbook to reflect the bundled map. Historical reports describe their own release state. |

## Removed from executable source

Four files were archived under [frontend prototypes](archive/frontend-prototypes/).
This preserves prior working-tree content while removing it from TypeScript and Vite inputs.

| Original path under apps/frontend/src | Reason |
| --- | --- |
| App.css | Starter stylesheet had no import or stylesheet link. |
| pages/officer/OfficerReports.tsx | No registered route or source import. Active report export is in InspectionDetail. |
| pages/officer/ComplianceRules.tsx | No registered route or source import. It duplicates obsolete presentation rather than the actual assessment API. |
| pages/officer/ComplianceRules.tsx.patch | Applies only to the unrouted historical prototype. |

This was a project-wide repository surface and dependency review. It does not
establish that every unreferenced symbol or optional dependency is dead. Final
removal of public compatibility APIs requires evidence about callers beyond
the checkout.
