# ComplianceSahayak

A local web portal that helps a Legal Metrology officer in India inspect packaged goods. The officer photographs a package. The portal reads the printed declarations, such as price, net quantity, dates and manufacturer. The officer checks them and records a decision.

**This is a prototype.**

- A person must check every value. Values are often wrong or missing.
- The ruleset is provisional and not legally approved.
- The portal gives no compliance verdict. Only the officer decides.

## What it does

1. **Capture.** Add photos of the printed panels and, if useful, the location.
2. **Review.** Compare each value with the photo and correct it. The original reading is kept.
3. **Assess.** Each rule shows *detected*, *not detected in these photos*, *officer must verify* or an *observation* about the text. *Not detected* is not a violation. The system result stays inconclusive.
4. **Decide.** Record a decision, lock the dossier and export a report. An enforcement notice needs a non-compliant decision by the officer.

Text reading and value extraction run on your own machine. No hosted OCR or AI service is called.

## Screenshots

These use development photos, which were also used to improve the extractor. Expect worse results on other packages.

![Declaration review with values read from the photos](docs/images/demo/3-declarations.png)

![Assessment showing each rule as detected or not detected](docs/images/demo/4-assessment.png)

The assessment screenshot shows an earlier, shorter version of the ruleset.

![Warning that one photo could not be read](docs/images/demo/5-unread-photo.png)

A five minute walkthrough is in the [demo script](docs/demo/DEMO_SCRIPT.md).

## Accuracy

Both figures use the **optional vision model**, which is off in a default install. There is no current test figure without it.

| Set | Labelled values read correctly | Read this as |
| --- | --- | --- |
| Development, 17 packages | 98 of 119 | Optimistic. The extractor was tuned on these packages. |
| Test, 8 packages | 35 of 57 | The better guide to new packages. |

On the test set, the portal showed 50 values: 35 correct, 14 wrong and 1 invented (a value for something the package did not have).

Limits of these figures:

- This was the third scoring of the same 8 test packages. One price fix was looked for after the price score fell between the first two, so the third score is not fully independent.
- The set is small, and one person labelled it. Nobody checked the labels.
- The photos were copies compressed by WhatsApp.
- The marketer or importer field is not counted, because the portal has no marketer field.

**Weakest fields: product name and manufacturer.** On the test set, 2 of 8 names and 2 of 7 manufacturers were correct. The brand or extra words are often taken as the name.

Other limits:

- Dot-printed, curved and glossy text is often misread or missed.
- Unit sale price, letter height, label placement and many other rules are not checked. They are on the officer's checklist.
- The ruleset still needs a lawyer's review. See [what is in it and what is open](docs/legal/CHANGES_FINAL.md).
- Tested on Apple Silicon macOS only.

## Architecture

```mermaid
flowchart LR
    Portal["React portal"] --> Proxy["Local proxy"]
    Proxy --> API["FastAPI backend"]
    API --> DB[("PostgreSQL")]
    API --> Files[("Photos and reports")]
    API --> Extract["Extraction service"]
    Extract --> OCR["PaddleOCR service"]
    Extract -. optional .-> VLM["Local vision model"]
```

| Part | Code |
| --- | --- |
| Portal (React, TypeScript, Vite) | [`apps/frontend/`](apps/frontend/) |
| Backend (FastAPI, SQLAlchemy, Alembic) | [`apps/backend/`](apps/backend/) |
| Extraction service | [`services/ai-ocr/ai/`](services/ai-ocr/ai/) |
| OCR service (PP-OCRv6 medium on ONNX Runtime) | [`services/ai-ocr/ocr_service/`](services/ai-ocr/ocr_service/) |
| Vision model worker | [`services/ai-ocr/vlm/`](services/ai-ocr/vlm/) |

The vision model (Qwen3-VL-4B, 4-bit) can propose a value that the extractor missed. A proposal is used only when OCR read the same words or digits on that photo. Its dates are only suggestions.

## Set up and run

You need an Apple Silicon Mac with [Homebrew](https://brew.sh). Installing needs an internet connection. Run all commands from the repository root.

### 1. Install

```sh
brew install python@3.14 python@3.11 node postgresql@14
git clone https://github.com/aayushroy1105/ComplianceSahayak
cd ComplianceSahayak

"$(brew --prefix python@3.14)/bin/python3.14" -m venv apps/backend/venv
apps/backend/venv/bin/python -m pip install -r apps/backend/requirements.txt
"$(brew --prefix python@3.14)/bin/python3.14" -m venv services/ai-ocr/ai/venv
services/ai-ocr/ai/venv/bin/python -m pip install -r services/ai-ocr/ai/requirements.txt
"$(brew --prefix python@3.11)/bin/python3.11" -m venv services/ai-ocr/ocr_service/venv
services/ai-ocr/ocr_service/venv/bin/python -m pip install -r services/ai-ocr/ocr_service/requirements.txt
(cd apps/frontend && npm ci)
```

The Python packages include PyTorch and PaddlePaddle, so allow a few gigabytes of disk space.

### 2. Download the OCR models

This downloads five PaddleOCR models, about 180 MB, into `local/demo/models`.

```sh
mkdir -p -m 700 local/demo
PADDLE_PDX_CACHE_HOME="$PWD/local/demo/models" PYTHONPATH=services/ai-ocr/ocr_service \
  services/ai-ocr/ocr_service/venv/bin/python -c \
  "from ocr_api.paddle_engine import ocr_engine; ocr_engine.initialize()"
```

### 3. Start the demo

```sh
demo() { apps/backend/venv/bin/python scripts/deployment/local_demo.py "$@"; }
demo init
demo start
demo seed
```

Open <http://127.0.0.1:8780>. Sign in with an account from `local/demo/demo-logins.json`. Choose **New Inspection** and upload [the sample image](tests/fixtures/sample_package.jpg), or photos of a real package.

Stop with `demo stop`. Start again later with `demo start`. In a new terminal, run the `demo() { ... }` line again first.

**Map View** shows pins on a plain background by default. To see streets, start with `demo --online-map start`. Add the flag on every start, and use `demo --online-map restart` when you restart. OpenStreetMap then receives the map areas you view, so use it only with test locations. A dossier gets a pin only if the browser shared your location when you created it.

The demo uses ports 8780 to 8784. To use others, add `--port NUMBER` before the command, and use the same number every time.

### Optional: the vision model

This downloads about 3 GB of model files, plus its Python packages. It uses about 4 GB of memory while it reads a dossier, and each dossier takes longer.

```sh
brew install uv
uv venv --python 3.11 services/ai-ocr/vlm/venv
uv pip install --python services/ai-ocr/vlm/venv/bin/python -r services/ai-ocr/vlm/requirements.txt
services/ai-ocr/vlm/venv/bin/python -c "from huggingface_hub import snapshot_download as d; \
  d('mlx-community/Qwen3-VL-4B-Instruct-4bit', revision='2fd8dacbdb8f1e54b8c005f081ec5bf79c56376b', local_dir='local/demo/models/vision')"
```

Restart the demo (`demo restart`). To turn the model off, delete `local/demo/models/vision` and restart.

## Tests

Extraction, OCR and portal:

```sh
(cd services/ai-ocr/ai && venv/bin/python -m pytest -q)
(cd services/ai-ocr/ocr_service && venv/bin/python -m pytest -q)
(cd apps/frontend && npm run lint && npm run typecheck && npm run build \
  && node --experimental-strip-types --test tests/*.test.ts)
```

The backend tests need a throwaway PostgreSQL database. This creates one in `local/test-pg` on port 8799:

```sh
pg="$(brew --prefix postgresql@14)/bin"
mkdir -p local
"$pg/initdb" -D local/test-pg -U test --auth=trust --encoding=UTF8 --locale=C
"$pg/pg_ctl" -D local/test-pg -o "-h 127.0.0.1 -p 8799 -k ''" -l local/test-pg.log -w start
"$pg/createdb" -h 127.0.0.1 -p 8799 -U test test

(cd apps/backend
 export POSTGRES_SERVER=127.0.0.1 POSTGRES_PORT=8799 POSTGRES_USER=test POSTGRES_PASSWORD=unused POSTGRES_DB=test
 export SECRET_KEY=test-only-key-that-is-at-least-32-characters
 venv/bin/python -m alembic upgrade head && venv/bin/python -m pytest -q)

"$pg/pg_ctl" -D local/test-pg -w stop
```

Some tests are skipped unless extra data or services are present. Browser tests need Chrome and Playwright; see [developer tests](docs/development/TESTING.md).

## Your data

Photos, the database, logins, models and backups are in `local/`, which git ignores. **`git clean -x` deletes all of it.**

## More

[Documentation index](docs/README.md) · [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) · [Local demo runbook](docs/deployment/LOCAL_DEMO_RUNBOOK.md) · [Rules source list](docs/legal/RULES_MANIFEST.md)
