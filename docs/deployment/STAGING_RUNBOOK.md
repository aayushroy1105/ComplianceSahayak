# ComplianceSahayak staging runbook

Use an owner-approved, isolated staging environment. Record the build SHA, database
and evidence volume identifiers, service versions, ingress configuration and
operator. Use generated package fixtures and dedicated test accounts. Review the
[release gate](STAGING_RELEASE_GATE.md) and [legal review](../legal/legal_review_2026.md).

## Provision and configure

1. Provision a separate PostgreSQL database and restricted application and migration
   roles. Use supported PostgreSQL with the extension capabilities required by the
   existing migrations. Grant the application role access to the migrated schema.
   Permit connections only from the approved services and operators.
2. Provision durable private storage at an absolute `UPLOAD_DIR`. Use the same
   mount path on every backend instance and in restore exercises. Size the volume
   for active and archived evidence and put temporary OCR files on a separate,
   bounded filesystem. Set service identities, access permissions, retention
   and disk alerts.
3. Install the backend, AI and OCR `requirements.txt` in separate environments.
   Use the frontend lockfile with `npm ci`. Pin the release runtime and cache
   the tested Paddle models. Record worker counts, CPU, RAM, and approved
   origins. No proxy or orchestration configuration ships in this repository.
4. Use [the staging template](../../staging.env.example) to set process environment
   settings separately for each service. Inject unique `SECRET_KEY` and
   `POSTGRES_PASSWORD` through the approved secret store. Set
   `ENVIRONMENT=production` on the backend process for secure cookies and startup
   validation. Use exact HTTPS entries in `BACKEND_CORS_ORIGINS`. Build with
   `VITE_API_BASE_URL=/api/v1` when the frontend and API share ingress. Keep
   `MOCK_AI=false` and `DEBUG=false`. The local backend example is for development.
5. Configure TLS at the actual reverse proxy and verify certificate chain,
   redirects and forwarded scheme/host handling. Trust forwarding headers only
   from the approved proxy. Serve history routes through the SPA fallback
   while keeping `/api/v1` routed to FastAPI. Keep AI, OCR and DB private.
   Apply the backend default 5 MiB image limit in upload checks. Allow bounded
   multipart overhead at ingress and test the threshold. Files must be JPEG,
   PNG or WebP with matching extensions and decoded format. Browser picker
   types help selection and the backend enforces the limit. Verify ingress
   upload and read deadlines against the chosen OCR timeout and retry budget.

## Release order and compatibility

1. Announce a maintenance window. Pause intake, drain API and OCR requests, and
   stop old backend writers before backup and migration. This repository uses
   request-driven extraction within web processes and has no deployed job queue
   or scheduler. Stop any deployment-specific retry worker or scheduler too.
2. Create and verify the coordinated backup below. Run
   `python -m alembic current`, `python -m alembic upgrade head`, and
   `python -m alembic current` from `apps/backend`. The expected head in
   this release is `b4f2e10284dd`. Confirm the bundled ruleset with
   `python -m app.services.legal_ruleset --activate`. Activation invalidates
   earlier assessments while preserving history and physical lock state.
3. Start OCR with `python -m uvicorn ocr_api.server:app --host HOST --port 8001` in
   `services/ai-ocr/ocr_service`. Start AI with
   `PYTHONPATH=.. python -m uvicorn extraction_api:app --host HOST --port 8002` in
   `services/ai-ocr/ai`. Start the backend with
   `python -m uvicorn app.backend_api:app --host HOST --port 8000` in
   `apps/backend`. Replace HOST with the approved service binding.
   Verify model initialization, then readiness and the end-to-end smoke.
4. Publish the matching frontend build and invalidate cached app entry points.
   Older frontend builds have mismatched workflow and role expectations. Older
   backend binaries do not enforce the active-ruleset lock invariant and can
   write rows without the new version binding. Do not run mixed backend writers.
   The current backend filters a retired field from older OCR responses, but
   staging should use the matched AI/OCR contract and verify it live.

## Reopen checks

Run the read-only probe from the repository root with the AI environment
active. Pass each approved non-loopback HTTPS hostname explicitly and run from
an approved private network. The tool refuses unapproved non-loopback endpoints
and follows no redirects.

```sh
python scripts/verification/staging_probe.py --timeout 8 \
  --approved-staging-host officer.staging.example \
  --approved-staging-host ai.staging.example \
  --approved-staging-host ocr.staging.example \
  health --backend https://officer.staging.example \
  --ai https://ai.staging.example --ocr https://ocr.staging.example
```

- Compare Alembic head and the singleton active version with the expected
  release on the approved DB. Confirm persistent storage and model readiness.
- Verify login and cookie flags at the proxy. Check missing CSRF, wrong origin,
  and anonymous requests. Test assigned, other officer and Admin roles using
  dedicated staging accounts and direct API requests. Confirm read-only Admin
  operational access, reasoned transfer and denied access for the former assignee.
- Create a synthetic dossier. Upload evidence, run OCR and test a controlled
  OCR failure without losing the prior result. Edit a declaration, assess,
  record a decision, require reasons for disagreement, archive and replace an
  image, then verify stale state until explicit reassessment. Lock with exact
  inconclusive acknowledgment, verify ordinary mutations fail, unlock as the
  other officer with a reason, and confirm no access was granted. Inspect audit,
  authorized downloads, Markdown reports and CSV formula safety.
- The existing backend acceptance and real Chrome fixtures automate these
  invariants locally. Run the documented README commands with disposable
  data. At staging, repeat the proxy-dependent checks and perform a full
  workflow on the approved test dossier. Confirm the staging legal version
  and attach the test report before reopening.
- For load, run the probe's `load --help`. Provide a generated JPEG, AI
  endpoint, worker count, concurrency, duration, request limit and timeout.
  The duration caps dispatch; in-flight requests can finish afterward. Record
  service-side CPU, RSS, disk, queue delay, worker counts and timeout rates using
  approved telemetry alongside the script's latency and throughput report.

## Recovery and rollback

1. Quiesce all writes, including extraction publication. Take a PostgreSQL
   custom-format dump and a snapshot or archive of `UPLOAD_DIR` at the same
   cutover. Label them as a pair, record checksums and store both privately.
   Use libpq or the approved secret store for credentials. Keep credentials
   out of shell command arguments and logs.
2. Provision an empty disposable restore DB and volume. Run
   `pg_restore --exit-on-error --dbname RESTORE_DB DB_DUMP`. Restore the
   evidence archive into the empty volume. Run
   `python scripts/verification/check_restored_evidence.py --database RESTORE_DB --uploads RESTORE_VOLUME --original-uploads ORIGINAL_VOLUME`.
   Confirm checksums, active and archived counts, and any size-only legacy
   entries. Before serving, mount absolute-path evidence at its original
   location. A checksum check against a remapped directory alone does not
   change the paths in PostgreSQL.
3. Compare declarations, assessments, decisions, audit and legal activation
   records. Start an isolated backend against the restored pair and try an
   authorized active and archived download, plus a denied download. Record
   elapsed recovery time and success criteria.
4. If migration fails, keep traffic closed and inspect the actual Alembic
   revision. If a rollback is required, preserve a fresh pair of the failed
   deployment's database and evidence before restoring the verified pre-release
   pair. Reconcile writes since the backup with the owner before restoring.
   Never force a downgrade past a history guard. Validate the old application
   against the restored pair before reopening. Keep audit retention,
   monitoring, request limits and recovery objectives in the staging gate.
