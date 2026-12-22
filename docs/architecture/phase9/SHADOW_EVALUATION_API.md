# Shadow evaluation API

Default-off backend settings are `SHADOW_EVALUATION_ENABLED=false`, `SHADOW_MAPPING_PATH=null` and `SHADOW_MAPPING_SHA256=null`. For an isolated test deployment enable the flag and configure an operator-controlled local copy of the Phase 8 mapping and its expected SHA-256. An evidence snapshot requires the existing remediation capability to create that snapshot. The lookup can run without creating one. Register the parent corpus in the existing disposable store to verify citations. No setting was changed in the existing demo.

| Method and path under /api/v1/inspections | Purpose |
| --- | --- |
| GET /{dossier}/shadow/registry/{candidate} | Read original and normalized research record, pinned release, mapping digest and amendment proposals. This is metadata retrieval and does not assert citation verification. |
| POST /{dossier}/shadow/evaluations/{candidate} | Read-only technical evaluation with `research_release_id`, `research_release_sha256`, ISO `event_date` and optional `snapshot_id`. It returns the exact pin, candidate and evaluator versions, actor/date/time, original source citations/hashes, snapshot binding/digest, technical state and blockers. |

POST accepts only an existing snapshot UUID. It cannot accept arbitrary source paths, evidence bytes, authoritative evidence flags or client identity. Evidence diagnostics expose matching, contradictory and insufficient observations independently of the primary quarantine/source block. Without verified sources, no snapshot diagnostic can be promoted to a match. Responses are private and covered by existing no-store middleware.

Wrong release or event pin returns 409. Unknown or inaccessible dossier, candidate or snapshot returns 404. Standard session and role checks return 401/403. Malformed requests or a future event return 422. Missing or malformed configured mapping returns 503. If the sealed parent is missing or fails verification the response reports SOURCE_UNVERIFIED and suppresses matching observations.

“Matching” refers to compatible observations for the documented technical inputs. It does not identify legal applicability, compliance or a satisfied exemption. Duplicate reads create no records. Each response carries its own timestamp.
