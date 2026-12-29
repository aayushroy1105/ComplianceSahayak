# ComplianceSahayak

**Photograph a package, get its declarations filled in, and inspect it with the rules beside you.**

ComplianceSahayak is a web portal for Legal Metrology inspections of packaged goods in India. It reads the printed details from photos, such as price, net quantity, dates and manufacturer, and guides the officer from evidence to a locked report. Everything runs on your own machine, with no hosted OCR or AI service.

It is a student-built prototype: the officer checks each value and makes the decision.

## What it does

1. **Capture.** Add photos of the printed panels and, if useful, the location.
2. **Review.** Compare each value with its photo and correct it. The original reading is kept.
3. **Assess.** See each rule as *detected*, *not detected in these photos*, *officer must verify* or an *observation* about the text, with its source.
4. **Decide.** Record a decision, lock the dossier and export a report. An enforcement notice needs the officer's non-compliant decision.

## Screenshots

![Declaration review with values read from the photos](docs/images/demo/3-declarations.png)

![Assessment showing each rule with its status](docs/images/demo/4-assessment.png)

![Warning that one photo could not be read](docs/images/demo/5-unread-photo.png)

The screenshots use packages that were also used to build the extractor, and the assessment view shows an earlier, shorter ruleset. A five minute walkthrough is in the [demo script](docs/demo/DEMO_SCRIPT.md).

## Accuracy

Measured on a hand-labelled set of 25 real packages, with the optional local vision model:

| Set | Labelled values read correctly |
| --- | --- |
| Test, 8 packages kept apart from development | **35 of 57 (61%)** |
| Development, 17 packages used to build the extractor | 98 of 119 (82%) |

The test figure is the better guide to new packages. It was 22 of 57 before the latest round of work.

- Net quantity (7 of 7), consumer care (8 of 8) and country of origin (3 of 3) were the strongest fields on the test set.
- Product name (2 of 8) and manufacturer (2 of 7) are the hardest, and the next thing to improve.
- Of 50 values shown, 35 were correct, 14 wrong and 1 was for something the package did not have, so review matters.

How it was measured: the test packages were scored three times, and one price fix was prompted by an earlier score. One person labelled the set, the photos were WhatsApp-compressed, and the marketer field is not counted. There is no current test figure without the vision model, which is off by default.

## Current scope

- The ruleset is provisional and awaits legal review. The portal gives no compliance verdict. See [what is covered and what is open](docs/legal/CHANGES_FINAL.md).
- Letter height, label placement and similar rules are on the officer's checklist, not checked automatically.
- Dot-printed, curved and glossy text is harder to read.
- Tested on Apple Silicon macOS.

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
