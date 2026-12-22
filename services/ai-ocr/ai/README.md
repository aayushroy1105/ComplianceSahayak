# AI Service

This is the AI service for the Legal Metrology Packaged Commodity Compliance System prototype.

## Requirements

- Python 3.10+
- Dependencies listed in `requirements.txt`

## Environment Setup

1. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set environment variables (e.g. in `.env`):
   ```
   MOCK_AI=true
   DEBUG_PIPELINE=false
   ```

The service loads the legal corpus from its parent directory. Set `CHROMADB_DIR`
to provision a persistent index at a configured location.

## Running the Service

```bash
PYTHONPATH=.. ./venv/bin/python -m uvicorn extraction_api:app --host 127.0.0.1 --port 8002
```
The service will be available at `http://127.0.0.1:8002`.

## Endpoints

- `GET /health`: Health check endpoint.
- `POST /ai/extract` extracts declarations without running legal assessment.
- `POST /ai/analyze` retains the legacy analysis contract.

## MOCK_AI Behavior

When `MOCK_AI=true` is set, the `/ai/analyze` endpoint returns a deterministic, static JSON response demonstrating the structured AI contract without executing OCR, RAG, or the Rule Engine. This is to verify system boundaries and integration points. With `MOCK_AI=false`, configure `OCR_SERVICE_URL` for the running OCR service.

## Testing

Run tests with `pytest`:
```bash
pytest tests/
```
