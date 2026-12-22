# System architecture

The Officer Portal sends requests to the backend. In the local demo a loopback proxy serves the Vite build and forwards API requests on the same origin. The backend checks session, CSRF, role, and dossier assignment as applicable. It stores dossier, declaration, assessment, decision, evidence, and audit metadata in PostgreSQL. Authorized API routes mediate access to file bytes. Keep the evidence volume private, including archived photos and stored reports.

The extraction route passes images to the AI service, which calls PaddleOCR and returns structured declaration candidates. OCR coordinates trace observations back to the source image. The backend records extraction against an evidence revision. Officers review and edit declarations before triggering assessment. The backend binds assessments and decisions to the relevant revisions and active ruleset version. The backend enforces assessment and lock rules. The assigned officer records the decision separately.

The AI service retains a legacy advisory analysis route and the [runtime legal corpus](../../services/ai-ocr/legal_metrology_rules.md). The backend's assessment ruleset is tracked in PostgreSQL. Fresh loopback demos select the [provisional review catalogue](../legal/uq-001-uq-002/draft-ruleset-v1/README.md), which returns `INCONCLUSIVE` for officer review. See [legal coverage and primary sources](../legal/legal_review_2026.md).

The backend exposes the [Officer Portal API](backend/BACKEND_API_CONTRACT.md) and uses the [extraction client](backend/AI_CLIENT_CONTRACT.md) to submit photos. [PostgreSQL data model](backend/BACKEND_DATABASE_CONTRACT.md) describes persistence. The [local runbook](../deployment/LOCAL_DEMO_RUNBOOK.md) documents runtime topology and private state.
