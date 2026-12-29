# Development checks

Install the service environments in the [local demo runbook](../deployment/LOCAL_DEMO_RUNBOOK.md#components-and-prerequisites). Run each Python suite in its own virtual environment and from its service directory. The backend imports `app`, OCR imports `ocr_api`, and the extraction service has its own import root.

## Backend and database

From the repository root, enter the backend directory. Export the `POSTGRES_*` settings from [the backend environment example](../../apps/backend/.env.example) with values for a disposable PostgreSQL database whose role owns the database. Set `UPLOAD_DIR` to an absolute disposable directory and `SECRET_KEY` to a unique test value.

```sh
cd apps/backend
venv/bin/python -m alembic upgrade head
venv/bin/python -m alembic current
venv/bin/python -m pytest -q tests
```

The suite includes authentication and authorization, dossier workflow, reassignment, concurrent writes, evidence revisions and audit history. On a fresh disposable database, also run `venv/bin/python -m alembic downgrade 94ec2c35b4b0` and `venv/bin/python -m alembic upgrade head` to verify the current migration round trip. Keep historical databases out of downgrade drills.

With an isolated local demo running on port 8780, rerun the live-photo path from `apps/backend`:

```sh
PHASE3_LIVE_AI_URL=http://127.0.0.1:8783 venv/bin/python -m pytest -q tests/api/test_phase3_acceptance.py
```

The test defaults to the [shared synthetic fixture](../../tests/fixtures/sample_package.jpg). Set `PHASE3_PHOTO` to use a different approved synthetic fixture.

## AI and PaddleOCR

Run each block from the repository root.

```sh
(cd services/ai-ocr/ai && venv/bin/python -m pytest -q)
(cd services/ai-ocr/ocr_service && venv/bin/python -m pytest -q)
```

For the live OCR smoke inside the OCR suite, set `PADDLE_PDX_CACHE_HOME` to a populated model cache such as `local/demo/models` (absolute path), then run from `services/ai-ocr/ocr_service`:

```sh
RUN_PADDLE_SMOKE=1 PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True venv/bin/python -m pytest -q
```

AI tests include extraction, provenance, service clients, and legacy rule handling. OCR evaluation tools remain in [the AI workspace](../../services/ai-ocr/ai/tools/).

## Frontend and Chrome

```sh
cd apps/frontend
npm ci
npm run lint
npm run typecheck
VITE_API_BASE_URL=/api/v1 npm run build
node --experimental-strip-types --test tests/*.test.ts
PLAYWRIGHT_CHANNEL=chrome node --test tests/cssBuild.test.mjs tests/officerWorkflow.test.mjs
```

The browser suite requires Playwright and installed Chrome. If Playwright is
missing, install it in the ignored local folder with
`npm install --prefix local/tools playwright` from the repository root, and set
`PLAYWRIGHT_MODULE` to `local/tools/node_modules/playwright/index.mjs` as an absolute path. Set `PLAYWRIGHT_MODULE` to the absolute path of an externally installed Playwright `index.mjs` if it is outside the frontend package. The suite runs mock workflows by default. For real tablet and authorization coverage, set `PHASE3_BROWSER_BACKEND` to a disposable backend configured for the Vite preview origin `http://127.0.0.1:4173`. Provide two synthetic officers via `PHASE3_BROWSER_OFFICER` and `PHASE3_BROWSER_OTHER`, a shared test password via `PHASE3_BROWSER_PASSWORD`, and an optional synthetic admin via `PHASE4_BROWSER_ADMIN`.

For the candidate review browser checks, rebuild with `VITE_REMEDIATION_REVIEW=true` and run the browser suite with `FRONTEND_TEST_RESEARCH=true`. The separate live candidate review test also needs `REMEDIATION_REVIEW_ENABLED=true` on the disposable backend.
That test serves the portal on `http://127.0.0.1:55697`, so add that origin to
the backend's `BACKEND_CORS_ORIGINS` too, or saving an assessment returns 403.

For a same-origin deployment check with real OCR and isolated recovery, run the [demo smoke procedure](../deployment/LOCAL_DEMO_RUNBOOK.md#start-inspect-demonstrate-and-stop).
