# ComplianceSahayak

**Legal Metrology Officer Portal for packaged-commodity inspections in India.**

An officer photographs a package. The portal reads the declarations on it (price, net quantity, dates, manufacturer and more), shows each value beside the photo, and keeps the evidence, the assessment and the officer's decision in one dossier. Everything runs on one machine; no hosted AI or OCR service is used.

It is a prototype. **The values it reads are often wrong or missing, and its ruleset is not legally approved.** It never states that a package complies or does not comply.

[Measured accuracy](#measured-accuracy) · [Known limits](#known-limits) · [Run locally](#run-locally) · [Demo script](docs/demo/DEMO_SCRIPT.md) · [Architecture](#architecture)

[![System assessment showing each rule as detected or not detected in the photos](docs/images/demo/4-assessment.png)](docs/demo/DEMO_SCRIPT.md)

## How an inspection works

1. **Capture.** Add a photo of each printed panel and, if useful, the inspection location.
2. **Review.** Check every declaration against the photos and correct it. The original reading is kept. A photo that could not be read is named.
3. **Assess.** Value checks read *detected*, *not detected in these photos* or *officer must verify*. A few format checks report an *observation* about the text that was read. An officer checklist lists what photos cannot show, such as letter height and placement. *Not detected* and *observation* are not findings of a violation. The result is always inconclusive.
4. **Decide.** Record the officer's decision and lock the dossier. An enforcement notice needs a current non-compliant decision by the officer.

The ruleset is a provisional catalogue (version 5) of page-cited Packaged Commodities rules. [What it contains and what a lawyer still has to settle](docs/legal/CHANGES_FINAL.md) · [Consolidated text of Rules 2 to 18 and 26](docs/legal/CONSOLIDATED_RETAIL_PROVISIONS.md) · [Source manifest](docs/legal/RULES_MANIFEST.md).

## Measured accuracy

**On packages the extractor was not tuned on, about half of the labelled values are read correctly: 28 of 57.**

| Field | Test set (8 packages): before → now | Development set (17 packages): before → now |
| --- | --- | --- |
| Product name | 0 → 0 of 8 | 6 → 7 of 17 |
| Manufacturer name and address | 0 → 0 of 7 | 0 → 8 of 14 |
| Net quantity | 6 → 7 of 7 | 13 → 14 of 17 |
| Maximum retail price | 4 → 4 of 8 | 10 → 15 of 17 |
| Manufacturing or packing date | 1 → 2 of 8 | 9 → 14 of 17 |
| Expiry or best before | 2 → 4 of 8 | 8 → 14 of 16 |
| Consumer care | 7 → 8 of 8 | 13 → 14 of 15 |
| Country of origin | 2 → 3 of 3 | 6 → 6 of 6 |
| **Total** | **22 → 28 of 57** | **65 → 92 of 119** |

The test figures come from the run of 28 December 2026. The test set was **not** run again after the changes of 29 December (one price-reading fix, a second OCR look at a reduced copy of each photo, and the optional vision model, which is off unless installed). The development figures include those changes, without the vision model.

- **The development score is optimistic.** Those 17 packages were used to fix the extractor. The test packages were only scored, twice, with totals only.
- The set is small: 25 packages. One wrong or right value moves a test field by more than ten points.
- The photos are WhatsApp-compressed copies. Camera originals may score differently.
- One person labelled them. Nobody else checked the labels.
- The marketer or importer column is left out, because there is no marketer field. Counting it, the figures are 28 of 65 (test) and 93 of 128 (development).
- Of the 46 values the portal showed for the test packages, 28 were correct, 17 wrong and 1 was for something the package did not have.
- "Correct" for a manufacturer requires the company name, the PIN code and most of the address.


## Known limits

- Product names are the weakest field: the brand or extra words are often chosen.
- Every entry of the ruleset needs a lawyer's review. Which date selects the rules (inspection or manufacture) is one open question.
- Dot-printed, curved and glossy text is often misread or missed.
- There is no marketer field. A marketer is not reported separately.
- The retail or wholesale context of a package is usually unknown to the system.
- Unit sale price, letter height, placement on the display panel and many other rules are not read at all; they are checklist items for the officer.
- Product category is a rough guess and can be wrong.
- On very large dossiers, late OCR work can still exceed the backend's 10 minute timeout.
- The login delay is kept per server process.
- Tested on Apple Silicon macOS only. The CI workflow has not been run.
- Former built-in default secrets (a signing key and a database password) remain readable in git history. Do not reuse them anywhere.

## Optional local vision model (experimental)

A local model (Qwen3-VL-4B, 4-bit, Apache-2.0) can propose values that the extractor missed. **A proposal is used only when the OCR text of the same photo holds its words or digits**, and the field then waits for the officer. Text only the model saw, and every model date, is shown as a suggestion and used by no rule. It is off unless installed.

- On the 17 development packages, a full run raised the total from 89 to 95 of 119 with nothing invented and no field lost. That run was made before the reduced-copy OCR pass. With the pass, the model gives 98 of 119 on saved OCR text and saved model answers; this was not confirmed by a full run. **Both numbers are optimistic**: the prompt and two filters were chosen on those same packages.
- On a 16 GB Apple M5, with the demo running, it added about 13 seconds per package (21 to 34 seconds on average, 47 at most). The model peaked at 4 GB and ran only while a dossier was being read. Free memory fell to 17% and swap grew by 1.6 GB.
- **On a busy machine the model step is much slower**: 58 seconds was seen for a four-photo package.

To install, on Apple Silicon:

```sh
uv venv --python 3.11 services/ai-ocr/vlm/venv
uv pip install --python services/ai-ocr/vlm/venv/bin/python -r services/ai-ocr/vlm/requirements.txt
services/ai-ocr/vlm/venv/bin/python -c "from huggingface_hub import snapshot_download as d; \
  d('mlx-community/Qwen3-VL-4B-Instruct-4bit', revision='2fd8dacbdb8f1e54b8c005f081ec5bf79c56376b', local_dir='$HOME/.local/share/compliancesahayak-demo/models/vision')"
```

Restart the demo. Remove the `models/vision` folder to turn it off.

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

`demo_control` generates its own database passwords and signing key. To run the backend outside the demo, set `SECRET_KEY` and `POSTGRES_PASSWORD` yourself; see [the example file](apps/backend/.env.example). Neither has a default.

A demo initialised with an earlier version keeps its old ruleset. **Switching cannot be undone**: an activated version cannot be selected again, and current assessments become stale. Check the database encoding first, while the demo is running:

```sh
PGPASSWORD="$("$demo_python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["password"])' "$demo_state/demo.json")" \
  psql -h 127.0.0.1 -p 8781 -U demo_app -d compliance_demo -Atc 'SHOW server_encoding'
```

If the answer is not `UTF8`, do not switch; start a fresh demo with a new state directory and port. If it is `UTF8`, run:

```sh
demo_control stop
demo_control backup "$HOME/compliancesahayak-backup-before-ruleset"
demo_control adopt-provisional-ruleset
demo_control start
```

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
