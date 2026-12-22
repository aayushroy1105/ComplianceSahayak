# System architecture

The Officer Portal sends requests to the backend. In the local demo a loopback proxy serves the Vite build and forwards API requests on the same origin. The backend checks session, CSRF, role, and dossier assignment as applicable. It stores dossier, declaration, assessment, decision, evidence, and audit metadata in PostgreSQL. Authorized API routes mediate access to file bytes. Keep the evidence volume private, including archived photos and stored reports.

The extraction route passes images to the AI service, which calls PaddleOCR and returns structured declaration candidates. OCR coordinates trace observations back to the source image. The backend records extraction against an evidence revision. Officers review and edit declarations before triggering assessment. The backend binds assessments and decisions to the relevant revisions and active ruleset version. The backend owns the final assessment and lock lifecycle.

The AI service retains a legacy advisory analysis route and the [runtime legal corpus](../../services/ai-ocr/legal_metrology_rules.md). The backend's assessment ruleset is separate and tracked in PostgreSQL via Alembic migrations. See [legal coverage and primary sources](../legal/legal_review_2026.md).

The service-specific schema and contract documents are available under [backend](backend/), [frontend](frontend/), and the [AI service](../../services/ai-ocr/shared/AI_API_CONTRACT.md). The [local runbook](../deployment/LOCAL_DEMO_RUNBOOK.md) documents runtime topology and private state.
