# Phase 7 repository restructuring report

29 November 2026

**GO for owner-led local demo testing.** The same-origin demo passed with disposable PostgreSQL and isolated state. Staging, production and public Cloudflare deployment retain their separate release gates.

## Before and after

```text
Before                                After
SIH_FRONTEND/                         apps/frontend/
SIH_BACKEND/backend/                  apps/backend/
SIH_AI/{ai,ocr_service,shared}/        services/ai-ocr/{ai,ocr_service,shared}/
Root runbooks and structure audit     docs/deployment/ and docs/project/
Service and project reference docs    docs/architecture/, docs/development/,
                                        docs/legal/, docs/project/archive/
Root operational scripts              scripts/deployment/, scripts/verification/
Loose legacy scripts and prototypes   scripts/legacy/
AI service synthetic package JPEG     tests/fixtures/sample_package.jpg
```

Frontend, backend, AI and OCR moved in the original checkout. The backend's application, Alembic, configuration and test directories now sit directly under `apps/backend`. Python and TypeScript package boundaries remain intact. Backend tests run beside Alembic and `app`. Chrome and frontend unit tests use the Vite workspace. AI and PaddleOCR tests run separately because their Python import roots differ. The shared synthetic photo is the only cross-service fixture shared by all three workspaces.

## Moves, archives and cleanup

| Original location | New location and purpose |
| --- | --- |
| Root local demo and staging runbooks and release gate | [Deployment guides](../deployment/) |
| Root repository structure audit | [Phase 7A audit](REPOSITORY_STRUCTURE_AUDIT.md). Its old paths describe the original checkout. |
| Backend shared contracts and frontend contract documents | [Architecture references](../architecture/) |
| AI legal review | [Legal source review](../legal/legal_review_2026.md). A service-local relative symlink preserves the corpus hyperlink and exact corpus bytes. |
| AI and frontend project blueprints, implementation reports, and master instructions | [Project archive](archive/) and [development reference material](../development/). Historical reports preserve their original wording. |
| Ignored backend reports, including old environment and credential reports | `docs/project/archive/local-backend/`, still ignored and local. |
| Controller, proxy, OCR launcher and seeding helper | `scripts/deployment/`. The original scripts/local_demo.py entry point is a relative symlink to the moved controller. Both paths support the same commands, options and defaults. |
| Synthetic smoke test, staging probe and restore evidence check | `scripts/verification/`. The smoke test now checks stored-report bytes and authorization after restart and restore. It accepts prior records without report metadata. |
| Loose backend and AI/OCR experiments, frontend rewrites and prototype HTML | [Legacy archive](../../scripts/legacy/). These utilities are outside service test discovery and production entry points. |
| `e2e_auth_test.py` | `scripts/legacy/private/retired_user_portal_auth.py`, ignored. Inspected without executing it. It contains literals used for login against the retired User Portal. |
| `update_newscan.py` | `scripts/legacy/private/rewrite_user_portal_multi_angle_grid.py`, ignored. Rewrites controls and the multi-angle image grid in an older checkout. |
| `update_newscan_2.py` | `scripts/legacy/private/patch_user_portal_angle_conditions.py`, ignored. A separate edit that rewrites angle conditions in the same retired page. |
| Old backend login, credential, and account scripts | `scripts/legacy/private/backend/`, ignored. Review embedded values for reuse and rotate anywhere they remain valid. |

Removed Finder metadata, Python and pytest caches, and the old Vite `dist/` output. Retained dependency installations, private environment files, prior local logs and results, existing Chroma data, service assets, and evidence. The local inventory in `.phase7/` lists all original files and directories, each changed or moved path, cleanup entries, and the ignored environment wrapper repairs. It is private checkout metadata.

## Path repairs and developer handoff

- Updated root discovery, proxy module lookup, process launchers, migration and fixture paths, and path-specific ignore rules. Verified pip entry points and Bash activation in all three existing virtual environments.
- Kept the demo state outside the repository. The controller still derives the upload setting relative to the backend, which lets stored evidence and report keys resolve after an isolated restore. Its state directory and service port offsets remain stable.
- Connected the demo and staging AI index setting to `CHROMADB_DIR`, kept the former `CHROMA_PATH` as a fallback, and corrected the indexer's corpus lookup. The demo exercises extraction and backend assessment. It does not provision or establish readiness of a populated legacy vector index.
- Updated the [root README](../../README.md) and added the [system architecture](../architecture/SYSTEM_ARCHITECTURE.md) and [developer test guide](../development/TESTING.md). Deployment guides link to the current environment template, legal review and scripts.

## Automated validation

| Check | Result |
| --- | --- |
| Backend suite on disposable PostgreSQL | **112 passed**, including authentication and roles, upload validation, evidence lifecycle, audit history, reassignment, locking, and concurrency. |
| Backend acceptance with live AI and PaddleOCR | **3 passed**, including the live-photo extraction and provenance path. |
| Alembic | Fresh upgrades to `b4f2e10284dd`; current-head downgrade to `94ec2c35b4b0` and re-upgrade passed. A disposable ruleset activation history correctly blocked downgrade. |
| AI suite | **193 passed**, including extraction, provenance, OCR clients, and advisory rule handling. |
| PaddleOCR suite | **184 passed**, including opt-in live model loading and OCR smoke using the offline cache. |
| Frontend | **6 unit tests passed**, TypeScript check passed, production build succeeded. Vite reported its chunk-size warning. |
| Chrome | **4 passed**, including live PostgreSQL-backed tablet flow, admin/other-officer boundaries, lock and unlock, and evidence archival. |
| Local demo lifecycle | Init, migration, start, status, seed, login, upload, live OCR, declaration correction, assessment, decision, lock, restart, stop, backup and isolated restore passed. |

Validation used disposable loopback ports, test databases, evidence directories and copies of the offline OCR cache. PostgreSQL shared memory and loopback services required execution outside the restricted command sandbox. The disposable demo and restored services were shut down. Backup and restore verified two images, including one archived image. A fresh session after restart and restore matched both image hashes and the stored report hash. The other officer could not retrieve the dossier, images or report. The prior demo data was kept in place.

## Remaining exceptions and owner checks

- `SIH_BACKEND/backend/uploads/` is the only remaining old application path in the root. It contains pre-demo local files that existing database rows or developer tooling may reference by absolute path. The directory stays ignored and in place. A separate data migration with the corresponding database is needed before relocation.
- Other old-name references occur in Git history, the preserved Phase 7A audit, legacy utilities, and project-memory history. Current source, tests and deployment commands use the new paths. Local shell aliases and IDE launchers outside this repository were outside the inventory.
- The local demo gate does not cover public Cloudflare exposure, production infrastructure or qualified legal sign-off. Use the [staging gate](../deployment/STAGING_RELEASE_GATE.md) and [legal coverage notes](../legal/legal_review_2026.md) for those boundaries.
- Review old credential literals in the private archive for reuse. The legacy scripts were excluded from all test runs. The repository had no root license file, so this work grants no new license.

## Owner manual testing checklist

1. Follow the [prerequisite and environment commands](../deployment/LOCAL_DEMO_RUNBOOK.md#components-and-prerequisites). Select a private external state path and populate the approved offline Paddle cache for a fresh demo.
2. Use the controller from the repository root. Set `DEMO_STATE` to your intended state directory and use the same base port for every command.

   ```sh
   DEMO_STATE="$HOME/.local/share/compliancesahayak-demo"
   demo() { apps/backend/venv/bin/python scripts/deployment/local_demo.py --state "$DEMO_STATE" --port 8780 "$@"; }
   demo init
   demo start
   demo seed
   demo status
   ```

   For an existing demo, use its original state and port, start it, and use its existing login file. All six status checks should be true.
3. Open [the local Officer Portal](http://127.0.0.1:8780). Use the synthetic accounts in `"$DEMO_STATE/demo-logins.json"`. Follow the [inspection walkthrough](../deployment/LOCAL_DEMO_RUNBOOK.md#start-inspect-demonstrate-and-stop).
4. Run `demo restart` and check health. Sign in again if prompted and confirm the locked dossier, audit history and evidence remain available to the assigned officer.
5. Run `demo stop`. Follow the [paired backup and isolated restore drill](../deployment/LOCAL_DEMO_RUNBOOK.md#backup-and-isolated-recovery).

## Git safety

Original checkout `/Users/aayushroy/Projects/ComplianceSahayak`. Branch `main` and HEAD `e775e81756b037ad56c68145aa9e65aee1159f97` match the initial inventory. The index checksum and staged blob entries match exactly. No commits, pushes, branches, staging or unstaging occurred. The separate recovery copy was never opened or modified.

| Status class | Initial | Final |
| --- | ---: | ---: |
| Staged entries | 37 | 37 |
| Unstaged entries | 115 | 289 |
| Untracked entries | 56 | 329 |
| Ignored entries reported by Git | 114 | 39 |

The initial untracked count includes the inventory helper created to capture the baseline. There were 55 pre-existing untracked entries.

Git shows moved working-tree files as old-path deletions and new-path untracked files while their index entries stay intact. Prior deletions remain absent. The 335-file pre-change hash baseline matched 297 byte-identical moves and 21 byte-identical in-place files. The other 17 files have path, documentation or project-memory edits. `.phase7/before.json`, `.phase7/git-verification.json`, `.phase7/moves.json` and `.phase7/ignored-changes.json` record each status and migration. `.phase7/staged.patch` and `.phase7/unstaged.patch` preserve the initial Git diffs.

The root retains the README, Git policy files, staging environment template, application, service, documentation, script and fixture roots. The Git database, code index, project memory, private inventory, and legacy upload exception remain local. No runtime-only data was added to version control.
