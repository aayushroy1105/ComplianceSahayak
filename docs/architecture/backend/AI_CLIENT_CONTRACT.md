# Backend extraction client

The backend calls `POST /ai/extract` under `AI_SERVICE_URL`. The browser uploads evidence to the backend and receives structured declarations through the dossier workflow. The backend sends the current package photos to the extraction service as multipart data. The extraction service calls the OCR service at `POST /extract`.

The extraction response includes declaration candidates and source evidence. Where available, evidence identifies the input image and uses bounding boxes in source image pixels. The backend maps that evidence to dossier images and publishes only results for the current evidence revision. An extraction may propose values that need officer correction.

The backend owns assessment, decision, and lock state. The extraction service also exposes the legacy advisory `POST /ai/analyze` route. The portal's assessment uses the backend ruleset selected for that deployment.

- [Backend HTTP client](../../../apps/backend/app/clients/ai_client.py)
- [Extraction route and request parameters](../../../services/ai-ocr/ai/api/routes.py)
- [Extraction response models](../../../services/ai-ocr/ai/schemas/base.py)
- [OCR routes and response models](../../../services/ai-ocr/ocr_service/ocr_api/routes.py)
