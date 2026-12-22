# Officer Portal API

The browser talks to FastAPI under `/api/v1`. The backend serves the current OpenAPI schema at `/api/v1/openapi.json` when exposed directly in development. The local demo proxy intentionally hides this endpoint. Use the [route code](../../../apps/backend/app/api/routes/) and [request and response models](../../../apps/backend/app/schemas/) for the exact payloads.

## Sessions and access

`POST /auth/login` accepts form-encoded credentials, sets session and CSRF cookies, and returns the session selector. Send the selector as `X-Officer-Session` on protected requests. Send the CSRF value as `X-CSRF-Token` on protected writes. `POST /auth/logout` revokes the selected session. The [session guide](../../operations/PASS6_OFFICER_SESSIONS.md) covers HTTPS origins, stale tabs, and rollout.

The API checks the current account, role, and dossier assignment. An officer can edit assigned dossiers, while authorized administrators can read and reassign. File access is checked on the backend, including archived evidence and stored reports.

## Inspection workflow

| Operation | Endpoint under `/api/v1` |
| --- | --- |
| Create or list dossiers | `POST /inspections`, `GET /inspections` |
| Attach a package photo | `POST /inspections/{id}/images` |
| Extract declarations | `POST /inspections/{id}/extract` |
| Load workflow and ordered audit events | `GET /inspections/{id}/workflow`, `GET /inspections/{id}/workflow/audit` |
| Edit a declaration or run assessment | `PATCH /inspections/{id}/declarations`, `POST /inspections/{id}/assess` |
| Record a decision or lock the dossier | `POST /inspections/{id}/decisions`, `POST /inspections/{id}/lock` |
| Unlock or reassign | `POST /inspections/unlock`, `POST /inspections/{id}/reassign` |
| Read a prior declaration revision | `GET /inspections/{id}/revisions/{number}` |

Use the current workflow revision for writes that require a revision. On a conflict, reload the workflow before retrying. Assessment and decision records are separate. Locking validates the current assessment, decision, and evidence.

The optional remediation and shadow APIs add candidate review under explicit feature flags. Dossier deletion is enabled by the local loopback demo profile and stays disabled in staging and tunneled demos. See the [remediation evidence contract](REMEDIATION_EVIDENCE_CONTRACT.md) and [local demo runbook](../../deployment/LOCAL_DEMO_RUNBOOK.md).
