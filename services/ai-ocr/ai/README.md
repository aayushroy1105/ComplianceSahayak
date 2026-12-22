# Declaration extraction API

This service converts PaddleOCR results into proposed package declarations. Photo provenance and coordinates are returned when available. The backend selects the ruleset, runs the inspection assessment, and records the officer's decision.

## Run locally

Install the extraction service environment and start OCR using the [local demo runbook](../../../docs/deployment/LOCAL_DEMO_RUNBOOK.md). From this directory, point the extraction service at the running OCR API.

```sh
OCR_SERVICE_URL=http://127.0.0.1:8001 PYTHONPATH=.. \
  venv/bin/python -m uvicorn extraction_api:app --host 127.0.0.1 --port 8002
```

- `GET /health` reports service health.
- `POST /ai/extract` is the endpoint called by the backend.
- `POST /ai/analyze` provides the separate advisory analysis API. It uses the bundled [legacy legal corpus](../legal_metrology_rules.md). Set `CHROMADB_DIR` for the advisory index location.

Use `MOCK_AI=true` for fixture testing without live OCR. The local demo uses real OCR. Run `venv/bin/python -m pytest -q` from this directory. See the [backend client contract](../../../docs/architecture/backend/AI_CLIENT_CONTRACT.md) for integration details.
