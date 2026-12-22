# PostgreSQL data model

[Alembic migrations](../../../apps/backend/alembic/versions/) define the database schema. [SQLAlchemy models](../../../apps/backend/app/models/) show the application relationships. Run `python -m alembic heads` from `apps/backend` to find the migration head for your checkout.

| Data | Purpose |
| --- | --- |
| Accounts, officer profiles, and officer sessions | Identify the signed-in account and enforce role and dossier access. Session revocation takes effect on subsequent requests. |
| Dossiers and inspection images | Record assignment, evidence metadata, and active or archived photos. Authorized routes serve bytes from private storage. |
| Declaration revisions and extraction attempts | Retain extraction provenance and manual corrections. An attempt is associated with the evidence used for extraction. |
| Assessments and ruleset versions | Record the findings tied to the declarations, evidence revision, and ruleset used for assessment. |
| Officer decisions and audit events | Keep the officer's decision separate from system findings and preserve the order of workflow changes. |
| Candidate review records and legal corpus releases | Retain opt-in evidence and reviewed source data with their own version and provenance. |

Keep database and private storage backups paired. For operational procedures, see the [local recovery runbook](../../deployment/LOCAL_DEMO_RUNBOOK.md#backup-and-isolated-recovery) and [staging runbook](../../deployment/STAGING_RUNBOOK.md).
