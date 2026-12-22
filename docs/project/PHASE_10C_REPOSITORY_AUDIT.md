# Phase 10C repository audit

Reference baseline is the [Phase 10B removal and retention audit](PHASE_10B_REPOSITORY_AUDIT.md)
and [Phase 10 architecture](PHASE_10_CODEBASE_AUDIT.md#intended-architecture).
Phase 10C keeps the original application structure.

| Area | Verified path or dependency | Disposition |
| --- | --- | --- |
| Officer Portal and map | Vite/React, authorized inspection APIs, Leaflet and local India geography | Same-origin build and Chrome passed. Keep existing CSS and routes. |
| FastAPI and officer workflow | Workflow routes, authorization, versioned assessments, decisions and dossier history | Retain production APIs and tested compatibility routes. |
| PostgreSQL migrations and stored records | PostgreSQL models, Alembic through `b4f2e10284dd`, evidence and assessment binding | No migration added or removed. Disposable round-trip and preservation guard passed. |
| AI extraction and PaddleOCR | OCR API, confidence/geometry provenance, single current extractor | Keep both measured recognizer modes. Existing live acceptance and Paddle tests passed. |
| Legacy AI reasoning and catalogue | Kept as an existing analyze compatibility path | Migration or removal requires separately verified consumers. |
| Legal versions | Default evidence-review version, Gazette v2/v3 and old historical bindings | Preserve evaluators and catalogue bytes. Phase 10C runs from docs and a local verification script only. |
| Scripts, configuration and dependencies | Demo controller, proxy, PostgreSQL, AI and frontend environments | Retain existing entry points. Browser build requires `VITE_API_BASE_URL=/api/v1`. |
| Tests and historical docs | Test manifests, local source and OCR verification evidence, prior reports | Retain all. Project memory recorded the Chrome fixture correction. |

No executable files, migrations, dependencies, evidence, or historic reports
were removed. The Phase 10C additions are 15 requested artifacts, one Python
preview utility, and one test module. Browser and legal verification products
are in ignored `.phase7/phase10c/`. The original PDFs remain in the supplied
folder. Newly acquired government originals are hashed and retained locally
under that verification directory. No evidence from the recovery copy was used.
