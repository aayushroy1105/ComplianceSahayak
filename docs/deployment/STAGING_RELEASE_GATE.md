# ComplianceSahayak staging release gate

Apply this gate on a disposable database and an approved staging deployment.
Release evidence must identify the build, configuration, data set and examiner.

## Local controls and staging checks

| Area | Control in this checkout | Staging evidence required |
| --- | --- | --- |
| Secrets and authentication | With process environment `ENVIRONMENT=production`, backend startup rejects default or short application secrets, example DB passwords, debug mode, mock AI and non-HTTPS CORS origins. Login uses an HttpOnly session cookie and tab-specific session selector. Protected mutations check CSRF. | Inject `SECRET_KEY` and `POSTGRES_PASSWORD` from the approved secret store. Verify rotation, login throttling, session lifetime, cookie flags, origin enforcement and sanitized logs. |
| TLS and frontend origin | The client uses `VITE_API_BASE_URL`. The API uses `BACKEND_CORS_ORIGINS` as an exact list. | Verify certificates, redirects, forwarded headers, trusted origins and secure browser cookies at the actual proxy. Keep internal AI and OCR endpoints private. |
| Uploads and storage | `MAX_IMAGE_SIZE_MB` defaults to 5 MiB per image. JPEG, PNG and WebP require matching decoded content, MIME type and extension. `UPLOAD_DIR` holds evidence. | Set a proxy request limit that accounts for multipart overhead. Test over-limit requests and malformed images. Confirm capacity, retention, durable storage, permissions and restoration of both the DB and image files. |
| Worker capacity and retry | `AI_CONNECT_TIMEOUT`, `AI_READ_TIMEOUT`, `OCR_TIMEOUT` and `OCR_TIME_BUDGET_S` control application timeouts. OCR retries a connection failure once with 0.5 seconds of backoff, never a read timeout. A result with some unreadable photos publishes and names them; empty and malformed results do not publish. | Record CPU, memory, service worker counts, proxy deadlines and concurrency. Run worker termination and sustained load on staging. Check queuing, timeout rate, p95/p99 and request cancellation. |
| Database migration and rollback | Current head `f4d821a934b0` adds revocable officer sessions. Earlier revisions add versioned assessments, candidate review, and legal corpus storage. | Drain older binaries before migrating. Take coordinated DB and image backups, restore them into an isolated environment, compare all histories and file checksums, and rehearse rollback. Never force the downgrade past either guard. |
| Audit and history | The portal fetches audit events in pages of 50 by mutation order. The audit endpoint rechecks current access. Reports omit fetching audit and OCR attempt payloads. | Set durable audit retention and access policy. Measure large dossiers, especially unpaginated assessment, declaration and extraction attempt histories. |
| Error monitoring and cleanup | Transport failures return safe failure states. OCR is outside the dossier row lock. Backend `/api/v1/health` reports liveness. `/api/v1/ready` checks the DB ruleset and the AI HTTP health endpoint. | Alert on failed readiness, retries and stale result publication attempts. Probe OCR separately and run a fixture through the whole stack. Verify request and worker termination cleanup, temporary disk limits and orphan image reconciliation. |
| Access and exports | Admin reads and reassigns. Only the assigned officer operates a dossier. Profile-gated unlock returns no dossier data. CSV serialization neutralizes spreadsheet formulas. Report and image reads are scoped. | Repeat the role matrix through the actual proxy with two officers and an Admin. Inspect CSVs in the supported spreadsheet program and verify report and archived image authorization after reassignment. |

No target ingress, orchestration, secret-store, logging or backup configuration
is present in this checkout. Staging owners must supply and verify those controls.

## OCR evidence manifest

The existing local real photo is a development regression fixture. The generated
multi-panel and conflicting-price labels are synthetic controls. Keep a sealed
test cohort separate from both. Do not include customer images without permission.

Provide an evaluation manifest for `services/ai-ocr/ai/tools/evaluate_images.py --manifest`.
Each fixture has a stable `id`, `origin` (`domestic` or `international`),
`real`, `images` (panel names to JPEG paths), `fields` and `lines`.
Use source image pixels for each box. For each of the nine fields provide an expected
value, panel and box, or null for confirmed absence. Leave an unverified field
out of the annotations. For net quantity include printed text in `printed` and
normalized numeric value and unit in `value`. Add line transcriptions where possible.
Mark ambiguous cases and conflicting panels in the cohort notes. Do not score
an ambiguous value as a confirmed declaration. Preserve each original panel,
its language, capture conditions and annotation reviewer.

- Real domestic and international cohorts each need multiple commodities and
  package styles, including multilingual labels, curved surfaces, small text,
  low contrast, several panel views, poor focus, mixed date formats, price
  formats, and printed quantities that require conversion.
- Include missing values, conflicting declarations and ambiguous responsible
  parties. Report per-field precision, recall, exact match, source-image binding,
  bounding-box region accuracy and OCR line error where a transcription exists.
- Measure manual correction preservation and failed or obsolete publication
  separately with the PostgreSQL acceptance and concurrency suites.
- Use `python tools/measure_local_extraction.py --help` for bounded loopback
  load checks. Record hardware, worker counts, input mix, sample size, p50/p95/p99,
  timeout rate and failures. Local smoke results do not establish staging capacity.

Representative sealed real cohorts and an approved deployment are external gates.

## Qualified legal review

Ask a qualified reviewer to sign off each supported finding and scope claim.
Record the effective date, source, applicable commodity, exemptions and the
exact evaluator version. Keep unresolved questions in the checklist.

- [ ] Exemptions, exceptions, sectors and instrument effective dates.
- [ ] Manufacturing and expiry requirements and sector-specific markings.
- [ ] Cosmetics principal display panel, mark placement, colour and origin.
- [ ] Import-stage labelling, clearance, importer eligibility and supporting records.
- [ ] MRP and quantity presentation, legal units, format and tolerances.
- [ ] Physical measurement and obligations a package photograph cannot establish.

See [official sources and coverage](../legal/legal_review_2026.md). With current
partial coverage the evaluator reports `INCONCLUSIVE` and the officer records a
separate decision. This checklist requires human sign-off.
