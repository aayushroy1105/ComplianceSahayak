# ComplianceSahayak repository structure audit

**Phase 7A · 29 November 2026 · audit and planning**

Start with the deployment documents. Defer application, service and operational
script moves until the owner approves a path migration and a preservation plan
for the current index and working tree. Keep runtime legal data and service-owned
tests with their services. The proposed structure is feasible in stages.

This report is at the root because no documentation tree exists yet. Its path
was absent from the working tree, index and HEAD before exclusive creation.
The audit inspected source and configuration and did not run applications,
migration commands, test suites, or legacy scripts.

## 1. Current structure and every root entry

| Root entry | Purpose and evidence | Disposition |
| --- | --- | --- |
| `.git/` | Git control state and history. The current branch tracks `origin/main`. | D. Keep. |
| `.gitignore` | Repository ignore policy. Matches both generic outputs and specific old application paths. | D. Keep and audit patterns with future moves. |
| `.codegraph/` | CodeGraph index and local runtime files. The index directory has a Git-visible ignore file. | D. Keep. Reindex after a future move through the supported workflow. |
| `.projectmem/` | Project map, decisions, issues and local project-memory data. | D. Keep. Refresh path references only in a future authorized phase. |
| `.DS_Store` | Ignored Finder metadata. | D. Leave local. |
| `README.md` | Product guide, architecture, legal boundaries, startup and verification. | D. Keep as the root landing page. |
| `SIH_FRONTEND/` | Officer application, Vite tooling, browser and unit tests, UI assets, and historical design material. | C. Defer app-root move. |
| `SIH_BACKEND/` | FastAPI app under `backend/`, persistence, Alembic, API code and historical/manual helpers. | C. Defer app-root move. |
| `SIH_AI/` | Separate AI and PaddleOCR processes, runtime corpus, sample fixture and legal review material. | C. Defer service-root move. |
| `scripts/` | Local demo controller, companion processes and smoke, staging probe, evidence restore verification. | C. Move only as one operational group after fixing path discovery. |
| `LOCAL_DEMO_RUNBOOK.md` | Native loopback deployment, private state, optional tunnel, synthetic users and recovery. | B. Move to deployment docs and repair links. |
| `STAGING_RUNBOOK.md` | Approved staging prerequisites, drain/migrate/release order, smoke and paired recovery. | B. Move to deployment docs and repair links. |
| `STAGING_RELEASE_GATE.md` | Acceptance gate and open checks for deployment, real-photo evaluation and qualified legal review. | B. Move with the staging runbook. |
| `staging.env.example` | Untracked, secret-free process environment template spanning backend, AI, OCR and frontend build. Instructions require separate per-process settings. | D. Keep at root for discovery. Preserve independently configured local environments. |
| `e2e_auth_test.py` | Ignored, developer-owned ad hoc HTTP script. Targets localhost:8000, exercises old User and Officer credentials, reads evidence and GPS, and attempts review-status changes. It executes at module scope and embeds login material. | E. Keep in place and do not run. Verify owner intent privately. Current auth, scoped images and deprecated status coverage are in backend and browser tests. Review credential rotation if any embedded value was reused. |
| `update_newscan.py` | Ignored one-off editor for an absolute path under an older checkout. Uses regex and explicit replacement snippets to change selected-file controls and the image grid to multi-angle behavior. Writes the old User Portal `NewScan.tsx` in place. | E. Keep, do not execute. Check the old checkout with the owner before any archival. |
| `update_newscan_2.py` | Ignored follow-up editor for the same old absolute path. Performs three broad string replacements involving `selectedFile` and `angles.length`. It has different behavior from the first script and also writes in place. | E. Keep, do not execute. Inspect any historical target separately before archiving. |
| `REPOSITORY_STRUCTURE_AUDIT.md` | This newly created audit. | D. Keep here until an approved documentation tree exists. |

The three ignored root scripts have no Git-visible path and no runtime
registration was found. `NewScan.tsx` is an existing working-tree deletion
from prior User Portal retirement. An old absolute path may still name a
different checkout. No credential values or local environment contents were
read into this report.

### Application and data inventory

| Area | Active structure | Historical, local or generated material |
| --- | --- | --- |
| Frontend | `src/main.tsx`, explicit routes in `src/App.tsx`, auth/context/layout, API wrappers, Officer dashboard, intake, dossier, history, maps and analytics. Dossier composes declaration review, evidence actions and audit history. `public/` holds served static assets and `src/assets/` holds importable assets. Vite, TypeScript, PostCSS, Tailwind and Oxlint config, npm manifest and lockfile stay with the app. | `openapi.json` is a generated API snapshot in version control. `.stitch/`, design notes, prototype HTML and rewrite utilities are retained. `node_modules/`, `dist/`, test results, private `.env.local`, token file and analysis output are local or generated. OfficerReports and ComplianceRules are not registered routes and have existing local edits. |
| Backend | `backend/app/main.py` mounts routers for login, users, inspections, workflow, manufacturers and analytics. `app/core/` loads settings, `app/db/` manages async PostgreSQL sessions, and models, repositories, schemas, clients and services implement persistence, extraction, authorization, assessments, audit and reports. Alembic config and revision files are under `backend/`; canonical tests are `backend/tests/`. | Loose authentication scripts under `SIH_BACKEND/`, connection/analysis/date scripts and `save_image.py` under `backend/`, legacy reports and shared contracts. Local venv, logs, startup PID, scratch data, private credentials, SQLite file and uploads remain local. SQLite has no role in the current PostgreSQL configuration. |
| AI | `ai/main.py` mounts the extraction and legacy analysis routes. OCR client, preprocessing, classification, extraction and field arbitration build results with provenance. Applicability, RAG, embeddings and rule services support the advisory/legacy path. Requirements, pytest discovery and evaluation/load tooling are service-owned. | Legacy experiments and patch scripts at the AI project root are separate from supported `tests/`. `SIH_AI/.chroma_db/` and other Chroma locations are generated state. `sample_package.jpg` is a shared synthetic fixture. Ignored back-panel images remain private. |
| OCR | `ocr_service/app/main.py` initializes Paddle and mounts health and extraction. `app/engine.py`, enhancement, geometry and schemas preserve source coordinates and confidence. Requirements and tests are independent from the AI package. | Manual smoke script, local virtual environment, Python/pytest caches and installed Paddle models. The demo uses an external, private PaddleX cache under its state directory. |
| Legal | `SIH_AI/legal_metrology_rules.md` is a modified runtime corpus loaded by AI. Backend dossier assessment is a separate evaluator with active-version state and migrations in PostgreSQL. | `legal_review_2026.md` is an untracked source review and limitations document, eligible for documentation placement. Keep corpus provenance and effective-date materials intact. |
| Operational | `scripts/local_demo.py` invokes PostgreSQL, Alembic, Vite and Uvicorn; companions implement proxy, OCR shutdown, seeding and synthetic smoke. `staging_probe.py` checks explicitly selected endpoints; `check_restored_evidence.py` checks restored image references. | No tracked CI workflow, Docker/Compose, checked-in IDE launch file, ingress config, job scheduler or queue entry point was found. Ignore/build policy and developer notes still contain old paths. Do not infer that external shell aliases or IDE configs are absent. |

## 2. Confirmed path dependencies

| Dependency | Source evidence | Move implications |
| --- | --- | --- |
| Demo root and entry points | `scripts/local_demo.py` derives the repository from `__file__.parents[1]` and hard-codes all three application roots, Vite config, Alembic config, OCR launcher, seed and restore verifier paths. It adds the script directory to proxy module lookup. `local_demo_smoke.py` derives root at the same depth. | A scripts move needs new root detection and module lookup. An app move needs coordinated environment, executable, fixture and migration path updates. Runbooks give exact current invocations. |
| Backend imports and migration | `app/main.py` imports `app.*`; Alembic `script_location = %(here)s/alembic`, prepended path and `alembic/env.py` import backend settings/models. Service tooling expects its local venv. | Preserve the package and migrations together. Recreate the environment at the destination instead of moving an existing venv. Verify import roots, upgrade and guarded downgrade with disposable DBs. |
| Evidence paths | `app/core/config.py:ABSOLUTE_UPLOAD_DIR` joins a backend-derived base with `UPLOAD_DIR`. The demo computes `UPLOAD_DIR` relative to its backend root. Storage writes keys into PostgreSQL; image, extraction and report paths treat absolute and relative references differently. | Retain original volumes and historical paths. Verify old and new active/archived references, report downloads, snapshot checksums and restoration before any root move. Do not rewrite stored paths mechanically. |
| AI package and corpus | `ai/main.py` uses top-level `api`, `core`, `services` imports and loads a corpus relative to its parent. Supported launch uses `PYTHONPATH=..` for sibling shared modules. AI and OCR have separate environments and FastAPI entry points. | Keep the surrounding package layout when moving the whole service tree. Change the path anchors explicitly before separating corpus or shared contracts from it. |
| Corpus CLI and Chroma drift | `ai/services/rag/indexer.py` takes its DB location from `CHROMADB_DIR`, defaulting to `SIH_AI/.chroma_db`; the demo passes `CHROMA_PATH`. AI startup loads the corpus relative to its own file and does not read the configured `LEGAL_RULES_PATH` there. The indexer CLI computes a corpus location under `ai/`, while the checked-in corpus is above it. | Confirm alignment and actual index location in a separate approved change. Demo extraction and backend assessment passing do not prove the legacy index is initialized. Keep both legal files and all existing caches in place during the audit. |
| OCR cache and fixture | The demo preflights five model directories and sets `PADDLE_PDX_CACHE_HOME`; the OCR app initializes models at startup. `local_demo_smoke.py`, backend `test_phase3_acceptance.py`, and frontend `officerWorkflow.test.mjs` reference `SIH_AI/sample_package.jpg`. The test fallback can be overridden by `PHASE3_PHOTO`. | Preserve cache outside application directories. Keep the fixture with the AI tree until all consumers are updated atomically. Retain local photos and explicitly approved fixture provenance. |
| Frontend configuration | Vite reads `index.html`, local Vite/PostCSS config and public assets. TS project configs include source and Vite files relative to their own location. API wrapper reads `VITE_API_BASE_URL`; browser tests import Vite from the frontend project and use `FRONTEND_TEST_BUILD`, Playwright and the shared photo. | Keep npm manifest/lockfile, public assets and TS/Vite config together. Regenerate build, confirm static asset URLs and preserve same-origin `/api/v1`. Keep browser suite here for now. |
| Test discovery | AI and OCR each restrict pytest to `tests`; backend's `pytest.ini` configures asyncio and supported command explicitly selects `tests`. Loose scripts can execute operational work during broad collection. | Leave unit and integration suites colocated. Add a root E2E area only if new cross-service orchestration needs one. Do not move a legacy script into discovery. |
| Docs and ignore patterns | README links the staging gate and legal review. The staging runbook links the gate, legal review and root env template. The gate links the legal review. Local demo runbook links staging and embeds root-relative shell commands. Root ignore rules include literal SIH paths for Chroma, local images, outputs and scratch. | Update relative Markdown link targets and independently validate executable command paths. Update path-specific ignore rules before an app move, so private files never become accidental Git candidates. |

The runtime/config references above were confirmed in this checkout. External
caller paths, editor tasks, shell aliases, and any unpublished CI or deployment
configuration are owner checks. A tracked path hit is evidence of a reference,
and historical prose may need an archival note rather than a runtime edit.

## 3. Target structure and move register

Recommended immediate shape after approval. Brackets indicate additions
planned only when corresponding files are moved.

```text
README.md
.gitignore
staging.env.example
REPOSITORY_STRUCTURE_AUDIT.md
SIH_FRONTEND/
SIH_BACKEND/
SIH_AI/
scripts/
docs/
  deployment/     local demo runbook, staging runbook, staging gate
  legal/          legal review
```

Longer-term layout, subject to path migration approval.

```text
apps/
  frontend/       complete Vite workspace, assets and browser tests
  backend/        FastAPI package, Alembic, dependencies and PostgreSQL tests
services/
  ai-ocr/
    ai/           AI extraction, requirements, tools and tests
    ocr_service/  independent PaddleOCR runtime and tests
    shared/       shared AI code/contracts
    legal_metrology_rules.md
    sample_package.jpg
docs/
  architecture/   selected current design and clearly labelled historical notes
  deployment/     local and staging operating guides
  legal/          source review and applicability limitations
scripts/
  deployment/     demo, probes and recovery tools after root discovery is fixed
```

Keep the two AI/OCR process roots distinct. Reserve `scripts/development/` and
`scripts/maintenance/` for reviewed utilities with owners. Keep `tests/e2e/`
out of the plan until a cross-service harness warrants it. Empty folders offer
little navigation value.

Legend: **A** safe organization, **B** reference updates required, **C** defer
high-risk move, **D** retain location, **E** apparently obsolete or unrouted,
retain pending verification. Appendix A records staged and unstaged state
at file level for each group.

| Class / risk | Current → proposed | Status, reason and reference updates | Verification / recommendation |
| --- | --- | --- | --- |
| B / LOW | `LOCAL_DEMO_RUNBOOK.md` → `docs/deployment/LOCAL_DEMO_RUNBOOK.md` | Untracked. Makes demo discoverable. Update its staging link and add a root README entry. Commands still run from repository root. | Link check and command-path checks. Recommend in docs-only batch. |
| B / LOW | `STAGING_RUNBOOK.md` → `docs/deployment/STAGING_RUNBOOK.md` | Untracked. Fix relative references to legal review and root template. Gate link stays within deployment docs. | Link check and validate build/migration command paths. Recommend. |
| B / LOW | `STAGING_RELEASE_GATE.md` → `docs/deployment/STAGING_RELEASE_GATE.md` | Untracked. Update README inbound link and gate-to-legal link. | Link check. Recommend alongside runbook. |
| B / LOW | `SIH_AI/legal_review_2026.md` → `docs/legal/legal_review_2026.md` | Untracked review prose. Update README, staging runbook and gate; recheck official source links. Runtime corpus excluded. | Link check and verify no service loads this file. Recommend. |
| C / HIGH | `SIH_FRONTEND/` → `apps/frontend/` | Tracked clean/dirty, staged, untracked and ignored files coexist. Update controller/build, root docs, browser fixture and ignore paths. Preserve public URL layout and generated OpenAPI contract. | Reinstall from lockfile in new location, typecheck/build, frontend units, Chrome and direct proxy workflow. Defer. |
| C / HIGH | `SIH_BACKEND/backend/` → `apps/backend/` | Mixed Git state with private environment and uploads. Update import root, demo controller, docs, migration hooks, acceptance photo fallback and ignore paths. Preserve existing evidence-volume access. | Backend units/integration, clean and legacy upgrade, guarded downgrade, exact evidence/report restore and Chrome. Defer. |
| C / HIGH | `SIH_AI/{ai,ocr_service,shared,legal_metrology_rules.md,sample_package.jpg}` → matching children in `services/ai-ocr/` | Tracked and dirty/staged plus untracked paths. Keep component boundaries. Update service roots, Python environment, runtime corpus anchors, fixture consumers, cache configuration, docs and ignore paths. | AI/OCR pytest, live Paddle smoke, manifest shape/provenance, legacy corpus/index probe and demo extraction. Defer. |
| C / HIGH | `scripts/{local_demo.py,local_demo_proxy.py,local_demo_ocr.py,local_demo_seed.py,local_demo_smoke.py,check_restored_evidence.py,staging_probe.py}` → same files under `scripts/deployment/` | Seven current untracked files. Controller and smoke infer root at this depth; proxy is imported by module string, seed/OCR and recovery verifier are invoked by path, docs refer to all seven. Same group keeps operator commands discoverable. | Test exact start/status/restart/stop, wrong-origin denial, assigned/other access, smoke, backup and store restore. Defer until anchors are parameterized. |
| C / MEDIUM | Historical design notes spread across SIH directories → selected future `docs/architecture/` | No individual relocation recommended yet. Several documents are historical, some have local edits, and overlapping filenames describe different snapshots. | Identify canonical owner and check inbound links before creating an explicit move list. |
| E / HIGH if run | `e2e_auth_test.py`, `update_newscan.py`, `update_newscan_2.py` → retain present paths | Ignored developer files. See individual root findings. No supported route/test uses the retired User Portal; potential external manual use remains. | Owner review and source-only comparison, never execute as a relocation check. |
| E / MEDIUM | Unrouted `OfficerReports.tsx`, `ComplianceRules.tsx`, prototype HTML and historical route scripts → retain | Local work and possible manual demos. Explicit App route list omits both screens; templates and legacy contracts may be consumed separately. | Verify on intended demo routes with owner before proposing archival. |
| D | README, Git/tool metadata, root staging template, service requirements, npm lockfile, public assets, app-local configs and tests | Keep. Service-owned files move only with an approved whole-service migration. Never place runtime corpus, models or Alembic migrations in docs. Ignored data remains where configured. | Verify file ownership, import/build/ignore behavior and persisted references on any later move. |

No A move is needed for the four documents because each has a link to update.
This audit recommends no deletion. Loose maintenance scripts and older reports
remain in place until their provenance and manual usage are clarified.

## 4. README outline for a later phase

1. One paragraph explaining the Officer Portal and the packaged-commodity inspection problem.
2. Core workflow from assigned dossier and evidence through OCR, explicit assessment, decision, lock and audit.
3. Small service diagram and stack summary for React/Vite, FastAPI, PostgreSQL, AI and PaddleOCR.
4. Directory map linked to the actual application roots and detailed architecture.
5. Local demonstration quickstart linked to the runbook, with persistent state and offline model prerequisites.
6. Supported testing commands by service and which ones need local PostgreSQL, Chrome, or live OCR.
7. Legal and technical boundaries, including partial coverage and human review, photo quality, and loopback versus public verification.
8. Links to deployment gate, staging runbook, legal review, API contract and this audit.

## 5. Execution sequence and regression gates

1. Obtain approval for the intended moves. Capture a fresh porcelain status,
   staged and unstaged binary patches and untracked hashes. The current branch
   is dirty. Choose how the owner wants to preserve path identities and staged
   entries before moving any existing work.
2. Move documentation in one batch and update links. Keep shell commands
   anchored at repository root. Check all local links and ensure the legal
   corpus and config were excluded.
3. In a separate change, centralize operational root discovery and resolve the
   AI legal corpus and Chroma path discrepancies. Use explicit local state and
   a disposable launch. Verify the existing layout before touching directories.
4. Move one service group at a time. Recreate its venv or node_modules, verify
   ignored secrets and evidence remain ignored, and run the relevant gate.
   Keep the same private runtime state paths until separately approved. Move
   deployment scripts only when all their callers use the revised roots.
5. Finish with a full same-origin restart and restore from a paired backup.
   Compare Git inventory to the restructuring baseline, including directories
   that already contained deletions.

Run these commands with the documented local tool versions. The working
directories shown are current; substitute each verified new root after a move.
Use test PostgreSQL and private scratch storage. Use the approved Paddle cache,
bind every live service to loopback, and keep network installs opt-in.

| Gate | Commands and assertions |
| --- | --- |
| Source and docs | `git diff --check`; scan old path strings in source, config, scripts, links, and ignores. Check links resolve from the new document directory. Verify no unexpected Git-visible credentials, caches, datasets or evidence with `git status --porcelain=v2 --branch --untracked-files=all`. |
| Backend | From `SIH_BACKEND/backend`: `python -m pytest -q tests`. Repeat with `PHASE3_LIVE_AI_URL` and `PHASE3_PHOTO` for live-photo acceptance. Exercise current/legacy lock routes and role/concurrency cases in that suite. |
| Database | From the backend with disposable credentials: `python -m alembic heads`, `python -m alembic upgrade head`, `python -m alembic current`. On a fresh disposable schema test `python -m alembic downgrade 94ec2c35b4b0` then `python -m alembic upgrade head`; separately seed historical data and verify downgrade guards and history preservation. |
| AI and OCR | In each service environment: `python -m pytest -q`; for OCR also `RUN_PADDLE_SMOKE=1 python -m pytest -q` with the local cache. Launch AI from its project with `PYTHONPATH=.. python -m uvicorn main:app --host 127.0.0.1 --port 8002`; OCR uses `python -m uvicorn app.main:app --host 127.0.0.1 --port 8001`. Check extraction returns attributed fields and separately verify the approved legacy corpus/index path. |
| Frontend | In `SIH_FRONTEND`: `npm ci` or authorized offline equivalent, `npm run typecheck`, `VITE_API_BASE_URL=/api/v1 npm run build`, `node --experimental-strip-types --test tests/*.test.ts`, `PLAYWRIGHT_CHANNEL=chrome node --test tests/officerWorkflow.test.mjs`. Configure the runbook variables to run the real-backend Chrome case. |
| Demo and recovery | From root, use backend venv with `python scripts/local_demo.py --state STATE --port PORT init`, `start`, `seed`, `status`, `restart` and `stop` as appropriate. Run `python scripts/local_demo_smoke.py --port PORT --logins STATE/demo-logins.json --record STATE/smoke.json` in the AI venv. Use controller `backup ARCHIVE` and a separate `restore ARCHIVE` state and port. Repeat smoke with `--inspect-only`, verifying original lock, audit, authorized active/archived bytes and denial to the other officer. Test stored report retrieval too. |

## 6. Unresolved owner questions

- Which historical design and contract reports should remain near their
  services, and which should move to a clearly dated archive?
- Are any external IDE projects, shell aliases, test runners, or older clones
  wired to the current absolute paths? Who owns the three ignored root utilities?
- Which approved persistent locations should the AI legacy index and backend
  storage use after the reorganization? Confirm a recoverable copy of every
  pre-existing runtime state before any move.
- Confirm a docs-only first batch. Leave application, script, environment,
  migration and data moves for a later authorized change.

## 7. Git safety verification

Initial and final branch `main` at `e775e81756b037ad56c68145aa9e65aee1159f97`,
three commits ahead of `origin/main`. Staged / unstaged / untracked counts
were **37 / 115 / 54** initially and **37 / 115 / 55** finally.
The staged and unstaged binary patches and all 348 baseline Git-visible
path hashes or absence markers matched. The report is the sole status change.
No staging, Git history change, application change, or file relocation occurred.

## Appendix A. Complete Git-visible disposition

The table uses porcelain index/worktree status. `..` means tracked and
unchanged, and `??` means untracked. A destination on a C row is a deferred
option. The move register supplies risks, dependencies and tests for each
coordinated group. The three ignored root utilities are listed separately
in Section 1.

| Initial path | Git | Class | Disposition or proposed destination |
| --- | --- | --- | --- |
| `.codegraph/.gitignore` | `A.` | D | Retain |
| `.gitignore` | `M.` | D | Retain |
| `.projectmem/PROJECT_MAP.md` | `A.` | D | Retain |
| `.projectmem/config.toml` | `A.` | D | Retain |
| `.projectmem/issues/0001-phase-6-baseline-audit-w2-hero-banner-short-bran.md` | `??` | D | Retain |
| `.projectmem/issues/0002-extraction-retries-can-expire-the-authenticated.md` | `??` | D | Retain |
| `.projectmem/issues/0003-repeat-offender-summaries-use-other-officers-ins.md` | `??` | D | Retain |
| `.projectmem/issues/0004-extraction-promotes-ambiguous-glued-mrp-digits-a.md` | `??` | D | Retain |
| `.projectmem/issues/0005-locking-a-dossier-row-refreshes-away-eager-relat.md` | `??` | D | Retain |
| `.projectmem/issues/0006-legacy-engine-interprets-ocr-misses-as-confirmed.md` | `??` | D | Retain |
| `.projectmem/issues/0007-remediate-empty-ocr-publication-decision-orderin.md` | `??` | D | Retain |
| `.projectmem/issues/0008-phase-3-lock-prerequisites-and-archival-evidence.md` | `??` | D | Retain |
| `.projectmem/issues/0009-reassessment-after-image-archival-could-treat-oc.md` | `??` | D | Retain |
| `.projectmem/issues/0010-evidence-upload-accepted-mismatched-decoded-imag.md` | `??` | D | Retain |
| `.projectmem/issues/0011-dashboard-history-map-and-csv-lack-separate-curr.md` | `??` | D | Retain |
| `.projectmem/issues/0012-lock-freshness-accepts-any-nonblank-legal-versio.md` | `??` | D | Retain |
| `.projectmem/issues/0013-ocr-transport-fails-immediately-on-transient-tim.md` | `??` | D | Retain |
| `.projectmem/issues/0014-backend-health-response-hard-coded-database-and.md` | `??` | D | Retain |
| `.projectmem/issues/0015-phase-5-cleanup-audit-found-route-free-frontend.md` | `??` | D | Retain |
| `.projectmem/issues/0016-demo-restart-skipped-native-python-child-shutdow.md` | `??` | D | Retain |
| `.projectmem/issues/legacy_85b7-legacy-issue-fix-formatting-in-readme-md-for-ocr.md` | `A.` | D | Retain |
| `.projectmem/issues/legacy_f65d-legacy-issue-fix-inspection-analysis-authorizati.md` | `A.` | D | Retain |
| `.projectmem/plan.md` | `A.` | D | Retain |
| `.projectmem/summary.md` | `AM` | D | Retain |
| `LOCAL_DEMO_RUNBOOK.md` | `??` | B | docs/deployment/LOCAL_DEMO_RUNBOOK.md |
| `README.md` | `.M` | D | Retain |
| `SIH_AI/AI_APPLICABILITY_MAPPING_FIX_REPORT.md` | `..` | C | Retain pending historical/utility review |
| `SIH_AI/AI_MASTER_INSTRUCTIONS.md` | `.M` | C | Retain pending historical/utility review |
| `SIH_AI/PROJECT_BLUEPRINT.md` | `.M` | C | Retain pending historical/utility review |
| `SIH_AI/ai/README.md` | `.M` | C | services/ai-ocr/ai/README.md |
| `SIH_AI/ai/api/dependencies.py` | `..` | C | services/ai-ocr/ai/api/dependencies.py |
| `SIH_AI/ai/api/errors.py` | `..` | C | services/ai-ocr/ai/api/errors.py |
| `SIH_AI/ai/api/routes.py` | `MM` | C | services/ai-ocr/ai/api/routes.py |
| `SIH_AI/ai/clients/ocr_client.py` | `.M` | C | services/ai-ocr/ai/clients/ocr_client.py |
| `SIH_AI/ai/core/config.py` | `..` | C | services/ai-ocr/ai/core/config.py |
| `SIH_AI/ai/core/logging.py` | `..` | C | services/ai-ocr/ai/core/logging.py |
| `SIH_AI/ai/core/vision.py` | `..` | C | services/ai-ocr/ai/core/vision.py |
| `SIH_AI/ai/dump_blocks.py` | `..` | C | services/ai-ocr/ai/dump_blocks.py |
| `SIH_AI/ai/dump_minimalist_blocks.py` | `..` | C | services/ai-ocr/ai/dump_minimalist_blocks.py |
| `SIH_AI/ai/get_ocr.py` | `..` | C | services/ai-ocr/ai/get_ocr.py |
| `SIH_AI/ai/main.py` | `..` | C | services/ai-ocr/ai/main.py |
| `SIH_AI/ai/patch_all.py` | `..` | C | services/ai-ocr/ai/patch_all.py |
| `SIH_AI/ai/patch_date.py` | `..` | C | services/ai-ocr/ai/patch_date.py |
| `SIH_AI/ai/patch_date2.py` | `..` | C | services/ai-ocr/ai/patch_date2.py |
| `SIH_AI/ai/patch_general.py` | `..` | C | services/ai-ocr/ai/patch_general.py |
| `SIH_AI/ai/pytest.ini` | `..` | C | services/ai-ocr/ai/pytest.ini |
| `SIH_AI/ai/requirements.txt` | `..` | C | services/ai-ocr/ai/requirements.txt |
| `SIH_AI/ai/schemas/applicability.py` | `..` | C | services/ai-ocr/ai/schemas/applicability.py |
| `SIH_AI/ai/schemas/base.py` | `MM` | C | services/ai-ocr/ai/schemas/base.py |
| `SIH_AI/ai/schemas/rag.py` | `..` | C | services/ai-ocr/ai/schemas/rag.py |
| `SIH_AI/ai/schemas/vision.py` | `..` | C | services/ai-ocr/ai/schemas/vision.py |
| `SIH_AI/ai/services/applicability/catalogue.py` | `..` | C | services/ai-ocr/ai/services/applicability/catalogue.py |
| `SIH_AI/ai/services/applicability/engine.py` | `..` | C | services/ai-ocr/ai/services/applicability/engine.py |
| `SIH_AI/ai/services/classification/context_classifier.py` | `.M` | C | services/ai-ocr/ai/services/classification/context_classifier.py |
| `SIH_AI/ai/services/classification/product_classifier.py` | `MM` | C | services/ai-ocr/ai/services/classification/product_classifier.py |
| `SIH_AI/ai/services/extraction/arbitration.py` | `AM` | C | services/ai-ocr/ai/services/extraction/arbitration.py |
| `SIH_AI/ai/services/extraction/document.py` | `AM` | C | services/ai-ocr/ai/services/extraction/document.py |
| `SIH_AI/ai/services/extraction/dot_matrix.py` | `A.` | C | services/ai-ocr/ai/services/extraction/dot_matrix.py |
| `SIH_AI/ai/services/extraction/extractor.py` | `MM` | C | services/ai-ocr/ai/services/extraction/extractor.py |
| `SIH_AI/ai/services/extraction/lexicon.py` | `AM` | C | services/ai-ocr/ai/services/extraction/lexicon.py |
| `SIH_AI/ai/services/extraction/normalizer.py` | `..` | C | services/ai-ocr/ai/services/extraction/normalizer.py |
| `SIH_AI/ai/services/extraction/parsers/date_parser.py` | `MM` | C | services/ai-ocr/ai/services/extraction/parsers/date_parser.py |
| `SIH_AI/ai/services/extraction/parsers/entity_parser.py` | `MM` | C | services/ai-ocr/ai/services/extraction/parsers/entity_parser.py |
| `SIH_AI/ai/services/extraction/parsers/general_parser.py` | `MM` | C | services/ai-ocr/ai/services/extraction/parsers/general_parser.py |
| `SIH_AI/ai/services/extraction/parsers/mrp_parser.py` | `MM` | C | services/ai-ocr/ai/services/extraction/parsers/mrp_parser.py |
| `SIH_AI/ai/services/extraction/parsers/product_name_parser.py` | `AM` | C | services/ai-ocr/ai/services/extraction/parsers/product_name_parser.py |
| `SIH_AI/ai/services/extraction/parsers/quantity_parser.py` | `MM` | C | services/ai-ocr/ai/services/extraction/parsers/quantity_parser.py |
| `SIH_AI/ai/services/llm/__init__.py` | `..` | C | services/ai-ocr/ai/services/llm/__init__.py |
| `SIH_AI/ai/services/llm/generator.py` | `..` | C | services/ai-ocr/ai/services/llm/generator.py |
| `SIH_AI/ai/services/llm/mock_provider.py` | `..` | C | services/ai-ocr/ai/services/llm/mock_provider.py |
| `SIH_AI/ai/services/llm/prompts.py` | `..` | C | services/ai-ocr/ai/services/llm/prompts.py |
| `SIH_AI/ai/services/rag/embeddings.py` | `..` | C | services/ai-ocr/ai/services/rag/embeddings.py |
| `SIH_AI/ai/services/rag/indexer.py` | `..` | C | services/ai-ocr/ai/services/rag/indexer.py |
| `SIH_AI/ai/services/rag/retriever.py` | `..` | C | services/ai-ocr/ai/services/rag/retriever.py |
| `SIH_AI/ai/services/rules/__init__.py` | `..` | C | services/ai-ocr/ai/services/rules/__init__.py |
| `SIH_AI/ai/services/rules/engine.py` | `.M` | C | services/ai-ocr/ai/services/rules/engine.py |
| `SIH_AI/ai/services/rules/reason_codes.py` | `..` | C | services/ai-ocr/ai/services/rules/reason_codes.py |
| `SIH_AI/ai/services/rules/registry.py` | `.M` | C | services/ai-ocr/ai/services/rules/registry.py |
| `SIH_AI/ai/services/rules/validators/__init__.py` | `..` | C | services/ai-ocr/ai/services/rules/validators/__init__.py |
| `SIH_AI/ai/services/rules/validators/presence.py` | `.M` | C | services/ai-ocr/ai/services/rules/validators/presence.py |
| `SIH_AI/ai/temp_crop.jpg` | `..` | C | services/ai-ocr/ai/temp_crop.jpg |
| `SIH_AI/ai/test_ai_real.py` | `..` | C | services/ai-ocr/ai/test_ai_real.py |
| `SIH_AI/ai/test_extractor_local.py` | `..` | C | services/ai-ocr/ai/test_extractor_local.py |
| `SIH_AI/ai/test_re.py` | `..` | C | services/ai-ocr/ai/test_re.py |
| `SIH_AI/ai/test_regression.py` | `..` | C | services/ai-ocr/ai/test_regression.py |
| `SIH_AI/ai/tests/test_api.py` | `..` | C | services/ai-ocr/ai/tests/test_api.py |
| `SIH_AI/ai/tests/test_applicability.py` | `..` | C | services/ai-ocr/ai/tests/test_applicability.py |
| `SIH_AI/ai/tests/test_classification.py` | `.M` | C | services/ai-ocr/ai/tests/test_classification.py |
| `SIH_AI/ai/tests/test_coordinate_provenance.py` | `.M` | C | services/ai-ocr/ai/tests/test_coordinate_provenance.py |
| `SIH_AI/ai/tests/test_extraction.py` | `MM` | C | services/ai-ocr/ai/tests/test_extraction.py |
| `SIH_AI/ai/tests/test_extraction_benchmark.py` | `AM` | C | services/ai-ocr/ai/tests/test_extraction_benchmark.py |
| `SIH_AI/ai/tests/test_integration.py` | `.M` | C | services/ai-ocr/ai/tests/test_integration.py |
| `SIH_AI/ai/tests/test_llm_generator.py` | `..` | C | services/ai-ocr/ai/tests/test_llm_generator.py |
| `SIH_AI/ai/tests/test_ocr_client.py` | `.M` | C | services/ai-ocr/ai/tests/test_ocr_client.py |
| `SIH_AI/ai/tests/test_phase3_consumer_care.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_consumer_care.py |
| `SIH_AI/ai/tests/test_phase3_dates_origin.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_dates_origin.py |
| `SIH_AI/ai/tests/test_phase3_entities.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_entities.py |
| `SIH_AI/ai/tests/test_phase3_mrp.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_mrp.py |
| `SIH_AI/ai/tests/test_phase3_multi_image.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_multi_image.py |
| `SIH_AI/ai/tests/test_phase3_net_quantity.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_net_quantity.py |
| `SIH_AI/ai/tests/test_phase3_product_name.py` | `A.` | C | services/ai-ocr/ai/tests/test_phase3_product_name.py |
| `SIH_AI/ai/tests/test_phase4_generalisation.py` | `??` | C | services/ai-ocr/ai/tests/test_phase4_generalisation.py |
| `SIH_AI/ai/tests/test_phase5_reliability.py` | `??` | C | services/ai-ocr/ai/tests/test_phase5_reliability.py |
| `SIH_AI/ai/tests/test_phase6_reliability.py` | `??` | C | services/ai-ocr/ai/tests/test_phase6_reliability.py |
| `SIH_AI/ai/tests/test_rag.py` | `..` | C | services/ai-ocr/ai/tests/test_rag.py |
| `SIH_AI/ai/tests/test_rule_engine.py` | `.M` | C | services/ai-ocr/ai/tests/test_rule_engine.py |
| `SIH_AI/ai/tests/test_vision.py` | `..` | C | services/ai-ocr/ai/tests/test_vision.py |
| `SIH_AI/ai/tools/evaluate_images.py` | `??` | C | services/ai-ocr/ai/tools/evaluate_images.py |
| `SIH_AI/ai/tools/measure_local_extraction.py` | `??` | C | services/ai-ocr/ai/tools/measure_local_extraction.py |
| `SIH_AI/legal_metrology_rules.md` | `.M` | C | services/ai-ocr/legal_metrology_rules.md |
| `SIH_AI/legal_review_2026.md` | `??` | B | docs/legal/legal_review_2026.md |
| `SIH_AI/ocr_service/app/config.py` | `M.` | C | services/ai-ocr/ocr_service/app/config.py |
| `SIH_AI/ocr_service/app/engine.py` | `MM` | C | services/ai-ocr/ocr_service/app/engine.py |
| `SIH_AI/ocr_service/app/enhance.py` | `AM` | C | services/ai-ocr/ocr_service/app/enhance.py |
| `SIH_AI/ocr_service/app/geometry.py` | `..` | C | services/ai-ocr/ocr_service/app/geometry.py |
| `SIH_AI/ocr_service/app/main.py` | `..` | C | services/ai-ocr/ocr_service/app/main.py |
| `SIH_AI/ocr_service/app/routes.py` | `M.` | C | services/ai-ocr/ocr_service/app/routes.py |
| `SIH_AI/ocr_service/app/schemas.py` | `M.` | C | services/ai-ocr/ocr_service/app/schemas.py |
| `SIH_AI/ocr_service/pytest.ini` | `..` | C | services/ai-ocr/ocr_service/pytest.ini |
| `SIH_AI/ocr_service/requirements.txt` | `..` | C | services/ai-ocr/ocr_service/requirements.txt |
| `SIH_AI/ocr_service/scratch_smoke_test.py` | `..` | C | services/ai-ocr/ocr_service/scratch_smoke_test.py |
| `SIH_AI/ocr_service/tests/test_api.py` | `..` | C | services/ai-ocr/ocr_service/tests/test_api.py |
| `SIH_AI/ocr_service/tests/test_engine_geometry.py` | `..` | C | services/ai-ocr/ocr_service/tests/test_engine_geometry.py |
| `SIH_AI/ocr_service/tests/test_enhanced_ocr.py` | `A.` | C | services/ai-ocr/ocr_service/tests/test_enhanced_ocr.py |
| `SIH_AI/ocr_service/tests/test_geometry.py` | `..` | C | services/ai-ocr/ocr_service/tests/test_geometry.py |
| `SIH_AI/ocr_service/tests/test_phase4_dot_matrix_ocr.py` | `??` | C | services/ai-ocr/ocr_service/tests/test_phase4_dot_matrix_ocr.py |
| `SIH_AI/ocr_service/tests/test_phase5_ocr_arbitration.py` | `??` | C | services/ai-ocr/ocr_service/tests/test_phase5_ocr_arbitration.py |
| `SIH_AI/ocr_service/tests/test_phase6_ocr_recovery.py` | `??` | C | services/ai-ocr/ocr_service/tests/test_phase6_ocr_recovery.py |
| `SIH_AI/sample_package.jpg` | `..` | C | services/ai-ocr/sample_package.jpg |
| `SIH_AI/shared/AI_API_CONTRACT.md` | `.M` | C | services/ai-ocr/shared/AI_API_CONTRACT.md |
| `SIH_BACKEND/.gitignore` | `..` | D | Retain |
| `SIH_BACKEND/analyze_api.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/backend/.env.example` | `..` | C | apps/backend/.env.example |
| `SIH_BACKEND/backend/.gitignore` | `..` | C | apps/backend/.gitignore |
| `SIH_BACKEND/backend/alembic.ini` | `..` | C | apps/backend/alembic.ini |
| `SIH_BACKEND/backend/alembic/README` | `..` | C | apps/backend/alembic/README |
| `SIH_BACKEND/backend/alembic/env.py` | `..` | C | apps/backend/alembic/env.py |
| `SIH_BACKEND/backend/alembic/script.py.mako` | `..` | C | apps/backend/alembic/script.py.mako |
| `SIH_BACKEND/backend/alembic/versions/005aaa77f177_declarations_normalized_value_text_to_.py` | `..` | C | apps/backend/alembic/versions/005aaa77f177_declarations_normalized_value_text_to_.py |
| `SIH_BACKEND/backend/alembic/versions/1b35418670dd_add_share_token_fields_to_report.py` | `..` | C | apps/backend/alembic/versions/1b35418670dd_add_share_token_fields_to_report.py |
| `SIH_BACKEND/backend/alembic/versions/1d605ea4b436_initial_schema_14_tables_with_.py` | `..` | C | apps/backend/alembic/versions/1d605ea4b436_initial_schema_14_tables_with_.py |
| `SIH_BACKEND/backend/alembic/versions/3d4fd18549ce_add_normalized_unit_to_declarations.py` | `..` | C | apps/backend/alembic/versions/3d4fd18549ce_add_normalized_unit_to_declarations.py |
| `SIH_BACKEND/backend/alembic/versions/71ac29efbe01_officer_workflow.py` | `??` | C | apps/backend/alembic/versions/71ac29efbe01_officer_workflow.py |
| `SIH_BACKEND/backend/alembic/versions/82cb3a94df10_dossier_integrity.py` | `??` | C | apps/backend/alembic/versions/82cb3a94df10_dossier_integrity.py |
| `SIH_BACKEND/backend/alembic/versions/8360f233f70c_add_signals_classification_method.py` | `..` | C | apps/backend/alembic/versions/8360f233f70c_add_signals_classification_method.py |
| `SIH_BACKEND/backend/alembic/versions/94ec2c35b4b0_archive_evidence.py` | `??` | C | apps/backend/alembic/versions/94ec2c35b4b0_archive_evidence.py |
| `SIH_BACKEND/backend/alembic/versions/9f0769a301bf_add_enforcement_notices_table.py` | `..` | C | apps/backend/alembic/versions/9f0769a301bf_add_enforcement_notices_table.py |
| `SIH_BACKEND/backend/alembic/versions/b4f2e10284dd_active_legal_ruleset.py` | `??` | C | apps/backend/alembic/versions/b4f2e10284dd_active_legal_ruleset.py |
| `SIH_BACKEND/backend/alembic/versions/b8c2b0b2620b_rename_confirmed_to_locked.py` | `..` | C | apps/backend/alembic/versions/b8c2b0b2620b_rename_confirmed_to_locked.py |
| `SIH_BACKEND/backend/app/api/dependencies.py` | `.M` | C | apps/backend/app/api/dependencies.py |
| `SIH_BACKEND/backend/app/api/router.py` | `.M` | C | apps/backend/app/api/router.py |
| `SIH_BACKEND/backend/app/api/routes/__init__.py` | `..` | C | apps/backend/app/api/routes/__init__.py |
| `SIH_BACKEND/backend/app/api/routes/analytics.py` | `.M` | C | apps/backend/app/api/routes/analytics.py |
| `SIH_BACKEND/backend/app/api/routes/auth.py` | `.M` | C | apps/backend/app/api/routes/auth.py |
| `SIH_BACKEND/backend/app/api/routes/inspections.py` | `.M` | C | apps/backend/app/api/routes/inspections.py |
| `SIH_BACKEND/backend/app/api/routes/manufacturers.py` | `.M` | C | apps/backend/app/api/routes/manufacturers.py |
| `SIH_BACKEND/backend/app/api/routes/shared.py` | `.D` | D | Prior deletion, preserve |
| `SIH_BACKEND/backend/app/api/routes/users.py` | `..` | C | apps/backend/app/api/routes/users.py |
| `SIH_BACKEND/backend/app/api/routes/workflow.py` | `??` | C | apps/backend/app/api/routes/workflow.py |
| `SIH_BACKEND/backend/app/clients/__init__.py` | `..` | C | apps/backend/app/clients/__init__.py |
| `SIH_BACKEND/backend/app/clients/ai_client.py` | `.M` | C | apps/backend/app/clients/ai_client.py |
| `SIH_BACKEND/backend/app/core/config.py` | `.M` | C | apps/backend/app/core/config.py |
| `SIH_BACKEND/backend/app/core/security.py` | `..` | C | apps/backend/app/core/security.py |
| `SIH_BACKEND/backend/app/db/base.py` | `..` | C | apps/backend/app/db/base.py |
| `SIH_BACKEND/backend/app/db/session.py` | `..` | C | apps/backend/app/db/session.py |
| `SIH_BACKEND/backend/app/main.py` | `.M` | C | apps/backend/app/main.py |
| `SIH_BACKEND/backend/app/models/__init__.py` | `.M` | C | apps/backend/app/models/__init__.py |
| `SIH_BACKEND/backend/app/models/audit_log.py` | `.M` | C | apps/backend/app/models/audit_log.py |
| `SIH_BACKEND/backend/app/models/corrective_action.py` | `..` | C | apps/backend/app/models/corrective_action.py |
| `SIH_BACKEND/backend/app/models/declaration.py` | `..` | C | apps/backend/app/models/declaration.py |
| `SIH_BACKEND/backend/app/models/evidence.py` | `..` | C | apps/backend/app/models/evidence.py |
| `SIH_BACKEND/backend/app/models/inspection.py` | `.M` | C | apps/backend/app/models/inspection.py |
| `SIH_BACKEND/backend/app/models/inspection_image.py` | `.M` | C | apps/backend/app/models/inspection_image.py |
| `SIH_BACKEND/backend/app/models/legal_reference.py` | `..` | C | apps/backend/app/models/legal_reference.py |
| `SIH_BACKEND/backend/app/models/manufacturer.py` | `..` | C | apps/backend/app/models/manufacturer.py |
| `SIH_BACKEND/backend/app/models/notice.py` | `..` | C | apps/backend/app/models/notice.py |
| `SIH_BACKEND/backend/app/models/ocr_result.py` | `..` | C | apps/backend/app/models/ocr_result.py |
| `SIH_BACKEND/backend/app/models/officer.py` | `..` | C | apps/backend/app/models/officer.py |
| `SIH_BACKEND/backend/app/models/product.py` | `..` | C | apps/backend/app/models/product.py |
| `SIH_BACKEND/backend/app/models/report.py` | `..` | C | apps/backend/app/models/report.py |
| `SIH_BACKEND/backend/app/models/user.py` | `..` | C | apps/backend/app/models/user.py |
| `SIH_BACKEND/backend/app/models/violation.py` | `..` | C | apps/backend/app/models/violation.py |
| `SIH_BACKEND/backend/app/models/workflow.py` | `??` | C | apps/backend/app/models/workflow.py |
| `SIH_BACKEND/backend/app/repositories/__init__.py` | `..` | C | apps/backend/app/repositories/__init__.py |
| `SIH_BACKEND/backend/app/repositories/analytics_repository.py` | `.M` | C | apps/backend/app/repositories/analytics_repository.py |
| `SIH_BACKEND/backend/app/repositories/audit_repository.py` | `..` | C | apps/backend/app/repositories/audit_repository.py |
| `SIH_BACKEND/backend/app/repositories/inspection_repository.py` | `.M` | C | apps/backend/app/repositories/inspection_repository.py |
| `SIH_BACKEND/backend/app/repositories/manufacturer_repository.py` | `.M` | C | apps/backend/app/repositories/manufacturer_repository.py |
| `SIH_BACKEND/backend/app/repositories/user_repository.py` | `..` | C | apps/backend/app/repositories/user_repository.py |
| `SIH_BACKEND/backend/app/schemas/ai_result.py` | `.M` | C | apps/backend/app/schemas/ai_result.py |
| `SIH_BACKEND/backend/app/schemas/analytics.py` | `.M` | C | apps/backend/app/schemas/analytics.py |
| `SIH_BACKEND/backend/app/schemas/auth.py` | `..` | C | apps/backend/app/schemas/auth.py |
| `SIH_BACKEND/backend/app/schemas/common.py` | `..` | C | apps/backend/app/schemas/common.py |
| `SIH_BACKEND/backend/app/schemas/inspection.py` | `.M` | C | apps/backend/app/schemas/inspection.py |
| `SIH_BACKEND/backend/app/schemas/inspection_image.py` | `.M` | C | apps/backend/app/schemas/inspection_image.py |
| `SIH_BACKEND/backend/app/schemas/manufacturer.py` | `.M` | C | apps/backend/app/schemas/manufacturer.py |
| `SIH_BACKEND/backend/app/schemas/notice.py` | `..` | C | apps/backend/app/schemas/notice.py |
| `SIH_BACKEND/backend/app/schemas/report.py` | `.M` | C | apps/backend/app/schemas/report.py |
| `SIH_BACKEND/backend/app/schemas/user.py` | `..` | C | apps/backend/app/schemas/user.py |
| `SIH_BACKEND/backend/app/services/__init__.py` | `..` | C | apps/backend/app/services/__init__.py |
| `SIH_BACKEND/backend/app/services/analysis_service.py` | `.M` | C | apps/backend/app/services/analysis_service.py |
| `SIH_BACKEND/backend/app/services/auth_service.py` | `..` | C | apps/backend/app/services/auth_service.py |
| `SIH_BACKEND/backend/app/services/image_service.py` | `.M` | C | apps/backend/app/services/image_service.py |
| `SIH_BACKEND/backend/app/services/inspection_service.py` | `.M` | C | apps/backend/app/services/inspection_service.py |
| `SIH_BACKEND/backend/app/services/legal_ruleset.py` | `??` | C | apps/backend/app/services/legal_ruleset.py |
| `SIH_BACKEND/backend/app/services/manufacturer_service.py` | `..` | C | apps/backend/app/services/manufacturer_service.py |
| `SIH_BACKEND/backend/app/services/report_service.py` | `.M` | C | apps/backend/app/services/report_service.py |
| `SIH_BACKEND/backend/app/services/storage_service.py` | `..` | C | apps/backend/app/services/storage_service.py |
| `SIH_BACKEND/backend/app/services/workflow.py` | `??` | C | apps/backend/app/services/workflow.py |
| `SIH_BACKEND/backend/pytest.ini` | `..` | C | apps/backend/pytest.ini |
| `SIH_BACKEND/backend/requirements.txt` | `..` | C | apps/backend/requirements.txt |
| `SIH_BACKEND/backend/save_image.py` | `..` | C | apps/backend/save_image.py |
| `SIH_BACKEND/backend/test_ai_analyze.py` | `..` | C | apps/backend/test_ai_analyze.py |
| `SIH_BACKEND/backend/test_ai_conn.py` | `..` | C | apps/backend/test_ai_conn.py |
| `SIH_BACKEND/backend/test_date.py` | `..` | C | apps/backend/test_date.py |
| `SIH_BACKEND/backend/tests/api/test_ai_integration.py` | `.M` | C | apps/backend/tests/api/test_ai_integration.py |
| `SIH_BACKEND/backend/tests/api/test_analytics.py` | `.M` | C | apps/backend/tests/api/test_analytics.py |
| `SIH_BACKEND/backend/tests/api/test_auth.py` | `.M` | C | apps/backend/tests/api/test_auth.py |
| `SIH_BACKEND/backend/tests/api/test_dossier_concurrency.py` | `??` | C | apps/backend/tests/api/test_dossier_concurrency.py |
| `SIH_BACKEND/backend/tests/api/test_image_upload.py` | `.M` | C | apps/backend/tests/api/test_image_upload.py |
| `SIH_BACKEND/backend/tests/api/test_inspections.py` | `.M` | C | apps/backend/tests/api/test_inspections.py |
| `SIH_BACKEND/backend/tests/api/test_inspections_data.py` | `.M` | C | apps/backend/tests/api/test_inspections_data.py |
| `SIH_BACKEND/backend/tests/api/test_locations.py` | `.M` | C | apps/backend/tests/api/test_locations.py |
| `SIH_BACKEND/backend/tests/api/test_manufacturers.py` | `.M` | C | apps/backend/tests/api/test_manufacturers.py |
| `SIH_BACKEND/backend/tests/api/test_notices.py` | `.M` | C | apps/backend/tests/api/test_notices.py |
| `SIH_BACKEND/backend/tests/api/test_officer_workflow.py` | `??` | C | apps/backend/tests/api/test_officer_workflow.py |
| `SIH_BACKEND/backend/tests/api/test_phase3_acceptance.py` | `??` | C | apps/backend/tests/api/test_phase3_acceptance.py |
| `SIH_BACKEND/backend/tests/api/test_reports.py` | `.M` | C | apps/backend/tests/api/test_reports.py |
| `SIH_BACKEND/backend/tests/conftest.py` | `..` | C | apps/backend/tests/conftest.py |
| `SIH_BACKEND/backend/tests/test_database.py` | `.M` | C | apps/backend/tests/test_database.py |
| `SIH_BACKEND/backend/tests/test_imports.py` | `..` | C | apps/backend/tests/test_imports.py |
| `SIH_BACKEND/test_auth.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/test_auth2.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/test_auth_check.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/test_auth_check2.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/test_auth_rotate.py` | `..` | C | Retain pending historical/utility review |
| `SIH_BACKEND/test_auth_verify.py` | `..` | C | Retain pending historical/utility review |
| `SIH_FRONTEND/.gitignore` | `..` | C | apps/frontend/.gitignore |
| `SIH_FRONTEND/.oxlintrc.json` | `..` | C | apps/frontend/.oxlintrc.json |
| `SIH_FRONTEND/.stitch/DESIGN.md` | `..` | C | apps/frontend/.stitch/DESIGN.md |
| `SIH_FRONTEND/.stitch/designs/104a694992b84e1982a8489f55866fa5.json` | `..` | C | apps/frontend/.stitch/designs/104a694992b84e1982a8489f55866fa5.json |
| `SIH_FRONTEND/.stitch/designs/151f7e0589784c7ca4a6d158957eb065.json` | `..` | C | apps/frontend/.stitch/designs/151f7e0589784c7ca4a6d158957eb065.json |
| `SIH_FRONTEND/.stitch/designs/715f22e6db4047fda868a777216efd17.json` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/.stitch/designs/77af0229fdd24672985ec7d0499be0e2.json` | `..` | C | apps/frontend/.stitch/designs/77af0229fdd24672985ec7d0499be0e2.json |
| `SIH_FRONTEND/.stitch/designs/7ef31f48f36540869c46003604047d8d.json` | `..` | C | apps/frontend/.stitch/designs/7ef31f48f36540869c46003604047d8d.json |
| `SIH_FRONTEND/.stitch/designs/914ae4956b6f418a8bfd21b84d034947.json` | `..` | C | apps/frontend/.stitch/designs/914ae4956b6f418a8bfd21b84d034947.json |
| `SIH_FRONTEND/.stitch/designs/9a099f71f60a4985b0e3beb9972c011a.json` | `..` | C | apps/frontend/.stitch/designs/9a099f71f60a4985b0e3beb9972c011a.json |
| `SIH_FRONTEND/.stitch/designs/a70c3e0785844f5abdd41092e974f0ce.json` | `..` | C | apps/frontend/.stitch/designs/a70c3e0785844f5abdd41092e974f0ce.json |
| `SIH_FRONTEND/.stitch/designs/afcf03c9c06e43a48e29393b69a010be.json` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/.stitch/designs/b030ed45dc0042f3ba21ebd52a398831.json` | `..` | C | apps/frontend/.stitch/designs/b030ed45dc0042f3ba21ebd52a398831.json |
| `SIH_FRONTEND/.stitch/designs/bd55f89afb404cbbbdd05b92e176c97e.json` | `..` | C | apps/frontend/.stitch/designs/bd55f89afb404cbbbdd05b92e176c97e.json |
| `SIH_FRONTEND/.stitch/designs/de34f5557e6644ca990f025e8e63bec6.json` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/.stitch/designs/df70828f5ae0495283da7f9ee01cb525.json` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/.stitch/designs/fd165b6dd7134b37975bff36dc8ba41d.json` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/.stitch/metadata.json` | `.M` | C | apps/frontend/.stitch/metadata.json |
| `SIH_FRONTEND/AI_API_CONTRACT.md` | `.M` | C | apps/frontend/AI_API_CONTRACT.md |
| `SIH_FRONTEND/DATABASE_CONTRACT.md` | `.M` | C | apps/frontend/DATABASE_CONTRACT.md |
| `SIH_FRONTEND/FRONTEND_MASTER_INSTRUCTIONS.md` | `.M` | C | apps/frontend/FRONTEND_MASTER_INSTRUCTIONS.md |
| `SIH_FRONTEND/PROJECT_BLUEPRINT.md` | `.M` | C | apps/frontend/PROJECT_BLUEPRINT.md |
| `SIH_FRONTEND/README.md` | `.M` | C | apps/frontend/README.md |
| `SIH_FRONTEND/STITCH_IMPLEMENTATION_NOTES.md` | `.M` | C | apps/frontend/STITCH_IMPLEMENTATION_NOTES.md |
| `SIH_FRONTEND/convert.cjs` | `..` | C | apps/frontend/convert.cjs |
| `SIH_FRONTEND/fix_props.cjs` | `..` | C | apps/frontend/fix_props.cjs |
| `SIH_FRONTEND/fix_script.cjs` | `..` | C | apps/frontend/fix_script.cjs |
| `SIH_FRONTEND/index.html` | `..` | C | apps/frontend/index.html |
| `SIH_FRONTEND/manufacturer.html` | `..` | E | Retain until owner review |
| `SIH_FRONTEND/map.html` | `..` | E | Retain until owner review |
| `SIH_FRONTEND/openapi.json` | `.M` | C | apps/frontend/openapi.json |
| `SIH_FRONTEND/package-lock.json` | `..` | C | apps/frontend/package-lock.json |
| `SIH_FRONTEND/package.json` | `..` | C | apps/frontend/package.json |
| `SIH_FRONTEND/postcss.config.js` | `..` | C | apps/frontend/postcss.config.js |
| `SIH_FRONTEND/public/brand/compliancesahayak-logo.png` | `..` | C | apps/frontend/public/brand/compliancesahayak-logo.png |
| `SIH_FRONTEND/public/favicon.svg` | `..` | C | apps/frontend/public/favicon.svg |
| `SIH_FRONTEND/public/icons.svg` | `..` | C | apps/frontend/public/icons.svg |
| `SIH_FRONTEND/replace-icons.cjs` | `..` | C | apps/frontend/replace-icons.cjs |
| `SIH_FRONTEND/src/App.css` | `..` | C | apps/frontend/src/App.css |
| `SIH_FRONTEND/src/App.tsx` | `.M` | C | apps/frontend/src/App.tsx |
| `SIH_FRONTEND/src/api/analytics.ts` | `..` | C | apps/frontend/src/api/analytics.ts |
| `SIH_FRONTEND/src/api/auth.ts` | `..` | C | apps/frontend/src/api/auth.ts |
| `SIH_FRONTEND/src/api/client.ts` | `.M` | C | apps/frontend/src/api/client.ts |
| `SIH_FRONTEND/src/api/inspections.ts` | `.M` | C | apps/frontend/src/api/inspections.ts |
| `SIH_FRONTEND/src/api/manufacturers.ts` | `..` | C | apps/frontend/src/api/manufacturers.ts |
| `SIH_FRONTEND/src/api/reports.ts` | `..` | C | apps/frontend/src/api/reports.ts |
| `SIH_FRONTEND/src/api/types.ts` | `.M` | C | apps/frontend/src/api/types.ts |
| `SIH_FRONTEND/src/assets/hero.png` | `..` | C | apps/frontend/src/assets/hero.png |
| `SIH_FRONTEND/src/assets/react.svg` | `..` | C | apps/frontend/src/assets/react.svg |
| `SIH_FRONTEND/src/assets/vite.svg` | `..` | C | apps/frontend/src/assets/vite.svg |
| `SIH_FRONTEND/src/components/layout/AppLayout.tsx` | `.M` | C | apps/frontend/src/components/layout/AppLayout.tsx |
| `SIH_FRONTEND/src/components/layout/ProtectedRoute.tsx` | `.M` | C | apps/frontend/src/components/layout/ProtectedRoute.tsx |
| `SIH_FRONTEND/src/components/layout/Sidebar.tsx` | `.M` | C | apps/frontend/src/components/layout/Sidebar.tsx |
| `SIH_FRONTEND/src/components/layout/TopHeader.tsx` | `.M` | C | apps/frontend/src/components/layout/TopHeader.tsx |
| `SIH_FRONTEND/src/components/ui/BoundingBoxOverlay.tsx` | `..` | C | apps/frontend/src/components/ui/BoundingBoxOverlay.tsx |
| `SIH_FRONTEND/src/components/ui/EmptyState.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/components/ui/ErrorState.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/components/ui/Icon.tsx` | `..` | C | apps/frontend/src/components/ui/Icon.tsx |
| `SIH_FRONTEND/src/components/ui/LoadingState.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/components/ui/SecureImage.tsx` | `..` | C | apps/frontend/src/components/ui/SecureImage.tsx |
| `SIH_FRONTEND/src/components/ui/boundingBoxGeometry.ts` | `..` | C | apps/frontend/src/components/ui/boundingBoxGeometry.ts |
| `SIH_FRONTEND/src/config/navigation.ts` | `.M` | C | apps/frontend/src/config/navigation.ts |
| `SIH_FRONTEND/src/contexts/AuthContext.tsx` | `..` | C | apps/frontend/src/contexts/AuthContext.tsx |
| `SIH_FRONTEND/src/index.css` | `..` | C | apps/frontend/src/index.css |
| `SIH_FRONTEND/src/main.tsx` | `..` | C | apps/frontend/src/main.tsx |
| `SIH_FRONTEND/src/pages/auth/LoginPage.tsx` | `.M` | C | apps/frontend/src/pages/auth/LoginPage.tsx |
| `SIH_FRONTEND/src/pages/officer/Analytics.tsx` | `.M` | C | apps/frontend/src/pages/officer/Analytics.tsx |
| `SIH_FRONTEND/src/pages/officer/ComplianceRules.tsx` | `.M` | E | Retain until owner review |
| `SIH_FRONTEND/src/pages/officer/ComplianceRules.tsx.patch` | `..` | C | apps/frontend/src/pages/officer/ComplianceRules.tsx.patch |
| `SIH_FRONTEND/src/pages/officer/DeclarationReview.tsx` | `??` | C | apps/frontend/src/pages/officer/DeclarationReview.tsx |
| `SIH_FRONTEND/src/pages/officer/InspectionDetail.tsx` | `.M` | C | apps/frontend/src/pages/officer/InspectionDetail.tsx |
| `SIH_FRONTEND/src/pages/officer/Manufacturers.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/officer/Map.tsx` | `.M` | C | apps/frontend/src/pages/officer/Map.tsx |
| `SIH_FRONTEND/src/pages/officer/MapPage.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/officer/NewInspection.tsx` | `.M` | C | apps/frontend/src/pages/officer/NewInspection.tsx |
| `SIH_FRONTEND/src/pages/officer/OfficerDashboard.tsx` | `.M` | C | apps/frontend/src/pages/officer/OfficerDashboard.tsx |
| `SIH_FRONTEND/src/pages/officer/OfficerHistory.tsx` | `.M` | C | apps/frontend/src/pages/officer/OfficerHistory.tsx |
| `SIH_FRONTEND/src/pages/officer/OfficerReports.tsx` | `.M` | E | Retain until owner review |
| `SIH_FRONTEND/src/pages/officer/UnlockDossier.tsx` | `??` | C | apps/frontend/src/pages/officer/UnlockDossier.tsx |
| `SIH_FRONTEND/src/pages/shared/ReportView.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/user/NewScan.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/user/ScanDetail.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/user/ScanHistory.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/user/UserDashboard.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/pages/user/UserReportView.tsx` | `.D` | D | Prior deletion, preserve |
| `SIH_FRONTEND/src/types/auth.ts` | `.M` | C | apps/frontend/src/types/auth.ts |
| `SIH_FRONTEND/src/types/common.ts` | `..` | C | apps/frontend/src/types/common.ts |
| `SIH_FRONTEND/src/types/index.ts` | `..` | C | apps/frontend/src/types/index.ts |
| `SIH_FRONTEND/src/utils/assessment.ts` | `??` | C | apps/frontend/src/utils/assessment.ts |
| `SIH_FRONTEND/src/utils/csv.ts` | `??` | C | apps/frontend/src/utils/csv.ts |
| `SIH_FRONTEND/tailwind.config.js` | `..` | C | apps/frontend/tailwind.config.js |
| `SIH_FRONTEND/test-assets/dummy.png` | `..` | C | apps/frontend/test-assets/dummy.png |
| `SIH_FRONTEND/test-image.png` | `..` | C | apps/frontend/test-image.png |
| `SIH_FRONTEND/tests/assessment.test.ts` | `??` | C | apps/frontend/tests/assessment.test.ts |
| `SIH_FRONTEND/tests/boundingBoxGeometry.test.ts` | `..` | C | apps/frontend/tests/boundingBoxGeometry.test.ts |
| `SIH_FRONTEND/tests/csv.test.ts` | `??` | C | apps/frontend/tests/csv.test.ts |
| `SIH_FRONTEND/tests/officerWorkflow.test.mjs` | `??` | C | apps/frontend/tests/officerWorkflow.test.mjs |
| `SIH_FRONTEND/tsconfig.app.json` | `..` | C | apps/frontend/tsconfig.app.json |
| `SIH_FRONTEND/tsconfig.json` | `..` | C | apps/frontend/tsconfig.json |
| `SIH_FRONTEND/tsconfig.node.json` | `..` | C | apps/frontend/tsconfig.node.json |
| `SIH_FRONTEND/vite.config.ts` | `..` | C | apps/frontend/vite.config.ts |
| `STAGING_RELEASE_GATE.md` | `??` | B | docs/deployment/STAGING_RELEASE_GATE.md |
| `STAGING_RUNBOOK.md` | `??` | B | docs/deployment/STAGING_RUNBOOK.md |
| `scripts/check_restored_evidence.py` | `??` | C | scripts/deployment/check_restored_evidence.py |
| `scripts/local_demo.py` | `??` | C | scripts/deployment/local_demo.py |
| `scripts/local_demo_ocr.py` | `??` | C | scripts/deployment/local_demo_ocr.py |
| `scripts/local_demo_proxy.py` | `??` | C | scripts/deployment/local_demo_proxy.py |
| `scripts/local_demo_seed.py` | `??` | C | scripts/deployment/local_demo_seed.py |
| `scripts/local_demo_smoke.py` | `??` | C | scripts/deployment/local_demo_smoke.py |
| `scripts/staging_probe.py` | `??` | C | scripts/deployment/staging_probe.py |
| `staging.env.example` | `??` | D | Retain |
