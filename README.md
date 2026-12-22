# ComplianceSahayak

**Legal Metrology Officer Portal for packaged-commodity inspections in India.**

Upload a package label and review the extracted price, net quantity, and manufacturer alongside the original photo. The inspection dossier keeps that evidence, the system assessment, and the officer's decision together.

[Run locally](#run-locally) · [Portal screenshots](#portal-screenshots) · [Architecture](#architecture)

[![Officer dashboard showing recent inspections and separate counts for officer decisions and system assessments](docs/images/portal/dashboard.png)](docs/images/portal/dashboard.png)

## How an inspection works

1. **Capture.** Add front, back, or side photos and record the inspection location.
2. **Review.** Check declarations against the photos. OCR highlights the source text where coordinates are available. Correct any extraction errors before running the assessment.
3. **Decide.** Record the officer's decision and lock the dossier. The record retains earlier assessments and evidence revisions.

The demo's provisional ruleset returns `INCONCLUSIVE` and links findings to their sources. The officer records a separate decision. [Legal coverage and sources](docs/legal/legal_review_2026.md)

## Run locally

Follow the [setup guide](docs/deployment/LOCAL_DEMO_RUNBOOK.md) to install dependencies and prepare the PaddleOCR model cache. The verified setup uses Apple Silicon macOS, PostgreSQL 14, Node 26, Python 3.14 for the backend and extraction API, and Python 3.11 for OCR.

From the repository root, initialize a fresh demo and seed two test officers.

```sh
demo_python=apps/backend/venv/bin/python
demo_state="$HOME/.local/share/compliancesahayak-demo"

demo_control() {
  "$demo_python" scripts/deployment/local_demo.py --state "$demo_state" "$@"
}

demo_control init
demo_control start
demo_control seed
```

Open the [local portal](http://127.0.0.1:8780). Sign in with an account from `$demo_state/demo-logins.json`, select **New Inspection**, and upload the [sample package image](tests/fixtures/sample_package.jpg). Review the extracted declarations and record a decision.

Run `demo_control stop` when finished. For a seeded demo, resume with `demo_control start` using its original state directory and port.

## Portal screenshots

| Sign in | New inspection |
| --- | --- |
| [![Officer Portal sign-in form](docs/images/portal/sign-in.png)](docs/images/portal/sign-in.png) | [![New inspection form with photo upload controls and location notes](docs/images/portal/new-inspection.png)](docs/images/portal/new-inspection.png) |
| **Inspection dossiers** | **Analytics** |
| [![Dossier list with search, outcome filters, and CSV export](docs/images/portal/dossiers.png)](docs/images/portal/dossiers.png) | [![Analytics showing officer decisions, system assessments, and product categories](docs/images/portal/analytics.png)](docs/images/portal/analytics.png) |

[![Inspection map with grouped markers and links to recorded dossiers](docs/images/portal/inspection-map.png)](docs/images/portal/inspection-map.png)

*Map View with online tiles enabled. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The default local demo runs without street tiles.*

## Architecture

```mermaid
flowchart LR
    Portal["React Officer Portal"] --> Proxy["Local demo proxy"]
    Proxy --> API["FastAPI backend"]
    API --> DB[("PostgreSQL")]
    API --> Files[("Private photos and reports")]
    API --> Extraction["Declaration extraction API"]
    Extraction --> OCR["PaddleOCR API"]
```

The OCR API returns text and its location on each photo. The extraction API turns that text into proposed declarations. The backend checks dossier access and records each assessment against the evidence, declarations, and ruleset version used.

| Component | Entry point |
| --- | --- |
| Officer Portal · React, TypeScript, Vite | [`apps/frontend/`](apps/frontend/) |
| Backend · FastAPI, SQLAlchemy, Alembic | [`backend_api.py`](apps/backend/app/backend_api.py) |
| Declaration extraction | [`extraction_api.py`](services/ai-ocr/ai/extraction_api.py) |
| PaddleOCR | [`ocr_api/server.py`](services/ai-ocr/ocr_service/ocr_api/server.py) |

[Documentation index](docs/README.md) · [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) · [Developer tests](docs/development/TESTING.md) · [Staging runbook](docs/deployment/STAGING_RUNBOOK.md)
