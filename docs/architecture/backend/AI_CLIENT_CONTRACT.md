# AI Client Contract (Backend → AI Service)

**Project:** SIH 2026 — PS 26034  
**Version:** 1.0  
**Status:** DESIGN FREEZE  
**Canonical AI Contract:** [AI_API_CONTRACT.md](../../../services/ai-ocr/shared/AI_API_CONTRACT.md)

This document defines exactly how the Backend consumes the AI service. The response schema is defined in [AI_API_CONTRACT.md](../../../services/ai-ocr/shared/AI_API_CONTRACT.md) and is NOT duplicated here.

---

## 1. Endpoint

| Property | Value |
|---|---|
| **Method** | `POST` |
| **Path** | `/ai/analyze` |
| **Base URL** | Configured via `AI_SERVICE_URL` environment variable |
| **Full URL** | `{AI_SERVICE_URL}/ai/analyze` |
| **Content-Type** | `multipart/form-data` |

## 2. Request Format

The Backend sends a `multipart/form-data` request with the following fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | `file` | **Yes** | The actual binary image file. NOT base64. NOT a URL. The real file bytes. |
| `scan_id` | `string` | **Yes** | The inspection's `inspection_code` (e.g., `INS-2026-000001`). |
| `metadata` | `string` (JSON) | No | Optional JSON string with context (e.g., user-provided product category). |

### Important Constraints

- The `image` field MUST be the actual binary file content with the correct `Content-Type` (e.g., `image/jpeg`, `image/png`).
- Do NOT send `image_base64`, `image_url`, or `application/json` image payloads.
- The `metadata` field, if provided, MUST be a JSON-serialized string — not a nested multipart object.

### Example (pseudocode)

```python
import httpx

async def call_ai(image_bytes: bytes, filename: str, 
                  mime_type: str, scan_id: str, 
                  metadata: dict | None = None) -> dict:
    
    files = {"image": (filename, image_bytes, mime_type)}
    data = {"scan_id": scan_id}
    
    if metadata:
        data["metadata"] = json.dumps(metadata)
    
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{AI_SERVICE_URL}/ai/analyze",
            files=files,
            data=data,
        )
    
    return response.json()
```

---

## 3. Response Schema

The response schema is defined in [AI_API_CONTRACT.md](../../../services/ai-ocr/shared/AI_API_CONTRACT.md).

The Backend MUST validate the AI response against Pydantic models that exactly match the contract. The key top-level fields are:

- `success` (boolean)
- `scan_id` (string)
- `product` (object)
- `package_context` (object)
- `declarations` (array)
- `applicability` (object with `status` and `applicable_rule_ids`)
- `compliance` (object with `status`)
- `violations` (array)
- `corrective_actions` (array)
- `legal_references` (array)
- `evidence` (array)
- `review_required` (boolean)
- `review_reason` (string, nullable)
- `model_info` (object with 7 version fields)

On error, the AI returns:

- `success` = `false`
- `error_category` (string)
- `error_detail` (string)

Refer to [AI_API_CONTRACT.md §14](../../../services/ai-ocr/shared/AI_API_CONTRACT.md) for the complete error response schema.

---

## 4. HTTP Client Configuration

### 4.1 Base URL

| Variable | Example |
|---|---|
| `AI_SERVICE_URL` | `http://localhost:8001` or `http://ai-service:8001` |

The URL MUST be configurable via environment variable. It MUST NOT be hardcoded.

### 4.2 Timeout

| Setting | Value | Rationale |
|---|---|---|
| **Connect timeout** | 5 seconds | AI service should respond quickly to connection |
| **Read timeout** | 120 seconds | OCR + RAG + Rule Engine + LLM may take significant time |
| **Total timeout** | 130 seconds | Ceiling for entire request lifecycle |

These values SHOULD be configurable via environment variables:

```
AI_CONNECT_TIMEOUT=5
AI_READ_TIMEOUT=120
```

### 4.3 HTTP Client Library

Recommended: `httpx` (async-native, supports multipart file uploads).

Alternative: `aiohttp` or `requests` (sync fallback).

The AI client MUST be implemented as an async class to avoid blocking the FastAPI event loop.

---

## 5. Retry Policy

### 5.1 Retryable Failures

| Failure Type | Retryable? | Max Retries | Backoff |
|---|---|---|---|
| Connection refused / DNS failure | Yes | 2 | 1s, 2s |
| Timeout (read) | No | 0 | — |
| HTTP 502 Bad Gateway | Yes | 1 | 2s |
| HTTP 503 Service Unavailable | Yes | 2 | 1s, 2s |
| HTTP 429 Too Many Requests | Yes | 2 | Respect `Retry-After` header or 5s |
| HTTP 4xx (other) | No | 0 | — |
| HTTP 5xx (other) | No | 0 | — |

### 5.2 Non-Retryable Failures

- Timeout: AI pipeline is inherently slow; retrying immediately would likely fail again.
- HTTP 400/422: Request is malformed — retrying won't help.
- HTTP 500: Internal AI error — likely deterministic for same input.

### 5.3 Retry Implementation

```python
# Simplified retry logic
for attempt in range(max_retries + 1):
    try:
        response = await client.post(...)
        if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
            await asyncio.sleep(backoff_seconds[attempt])
            continue
        break
    except (httpx.ConnectError, httpx.ConnectTimeout):
        if attempt < max_retries:
            await asyncio.sleep(backoff_seconds[attempt])
            continue
        raise
```

---

## 6. Response Validation

### 6.1 Validation Flow

```
AI HTTP Response
↓
Check HTTP status code
↓
Parse JSON body
↓
Check success field
↓
If success=true: validate against AIAnalyzeResponse Pydantic model
If success=false: validate against AIErrorResponse Pydantic model
↓
Return typed result or raise structured exception
```

### 6.2 Validation Rules

1. **HTTP status must be 200** for a valid response. Any other status is treated as an error.
2. **Response body must be valid JSON.** If not, raise `AIResponseInvalidError`.
3. **`success` field must be present and boolean.** If missing, raise `AIResponseInvalidError`.
4. **If `success = true`:** Validate entire response against `AIAnalyzeResponse`. Any Pydantic validation error is treated as `AIResponseInvalidError`.
5. **If `success = false`:** Parse `error_category` and `error_detail`. Map to appropriate backend error.

### 6.3 Pydantic Validation Strategy

Use `model_validate()` (Pydantic v2) with strict validation:

```python
from pydantic import ValidationError

try:
    result = AIAnalyzeResponse.model_validate(response_json)
except ValidationError as e:
    raise AIResponseInvalidError(
        detail=f"AI response failed schema validation: {e.error_count()} errors",
        validation_errors=e.errors()
    )
```

---

## 7. Error Mapping

### 7.1 AI Error Categories → Backend Behavior

When the AI returns `success: false`, the `error_category` determines Backend behavior:

| AI `error_category` | Backend Behavior | `processing_status` |
|---|---|---|
| `INVALID_REQUEST` | Log error. Return 400 to frontend. | `FAILED` |
| `INVALID_IMAGE` | Log error. Return 422 (`INVALID_IMAGE`) to frontend. | `FAILED` |
| `OCR_FAILURE` | Log error. Return 502 (`AI_RESPONSE_INVALID`) to frontend. | `FAILED` |
| `EXTRACTION_FAILURE` | Log error. Return 502 to frontend. | `FAILED` |
| `CLASSIFICATION_FAILURE` | Log error. Return 502 to frontend. | `FAILED` |
| `LEGAL_CONTEXT_INSUFFICIENT` | Log warning. May still have partial results. | `FAILED` or `COMPLETED` (if compliance result exists) |
| `RAG_FAILURE` | Log error. Return 502 to frontend. | `FAILED` |
| `RULE_ENGINE_ERROR` | Log error. Return 502 to frontend. | `FAILED` |
| `LLM_FAILURE` | Log warning. **PRESERVE** any valid compliance result. | `COMPLETED` (partial) |
| `INTERNAL_ERROR` | Log error. Return 502 to frontend. | `FAILED` |

### 7.2 HTTP-Level Failures → Backend Behavior

| Failure | Backend Behavior | `processing_status` |
|---|---|---|
| Connection refused | After retries: return 503 (`AI_SERVICE_UNAVAILABLE`). | `FAILED` |
| DNS resolution failure | After retries: return 503. | `FAILED` |
| Read timeout | Return 503 (`AI_SERVICE_UNAVAILABLE`). | `FAILED` |
| HTTP 502/503 | After retries: return 503. | `FAILED` |
| HTTP 4xx | Parse body if possible, return 502. | `FAILED` |
| HTTP 5xx | Return 502 (`AI_RESPONSE_INVALID`). | `FAILED` |
| Malformed JSON | Return 502 (`AI_RESPONSE_INVALID`). Log raw response (truncated). | `FAILED` |
| Pydantic validation failure | Return 502 (`AI_RESPONSE_INVALID`). Log validation errors. | `FAILED` |

### 7.3 LLM Failure Preservation Rule

> **CRITICAL:** If the AI returns `success: true` with a valid `compliance.status` (e.g., `NON_COMPLIANT`) but `model_info.llm_version = "ERROR_TIMEOUT"` and empty `corrective_actions`, the Backend MUST:
>
> 1. Persist the compliance result as-is
> 2. Persist any violations that exist
> 3. Leave `corrective_actions` empty
> 4. Set `review_required = true`
> 5. Set `processing_status = COMPLETED`
>
> An LLM failure NEVER erases a valid deterministic Rule Engine compliance result.

---

## 8. Mock Mode

### 8.1 Configuration

| Variable | Value | Effect |
|---|---|---|
| `MOCK_AI` | `true` | Backend returns mock AI response instead of calling real AI |
| `MOCK_AI` | `false` or unset | Backend calls real AI service |

### 8.2 Mock Response Requirements

- The mock response MUST use the **exact same schema** as the real AI response (as defined in [AI_API_CONTRACT.md](../../../services/ai-ocr/shared/AI_API_CONTRACT.md)).
- The Backend MUST NOT create a separate mock-specific schema.
- The mock response MUST be valid against the `AIAnalyzeResponse` Pydantic model.

### 8.3 Mock Response Strategy

Provide deterministic mock responses that cover the main scenarios:

| Scenario | `compliance.status` | Violations | Review |
|---|---|---|---|
| Default / compliant | `COMPLIANT` | `[]` | `review_required: false` |
| Non-compliant (by product name heuristic) | `NON_COMPLIANT` | 1+ violations | `review_required: false` |
| Inconclusive (triggered by metadata flag) | `INCONCLUSIVE` | `[]` | `review_required: true` |

The mock MUST:
- Echo back the `scan_id` from the request
- Return populated `model_info` with version strings like `"mock-v1"`
- Return valid `applicable_rule_ids`
- Return valid `evidence` linked via `evidence_references` on violations

### 8.4 Mock Implementation

The mock AI response generator should be a function inside the AI client, NOT a separate HTTP service:

```python
class AIServiceClient:
    async def analyze(self, image, scan_id, metadata=None):
        if self.mock_mode:
            return self._generate_mock_response(scan_id)
        return await self._call_real_ai(image, scan_id, metadata)
```

---

## 9. Idempotency

### 9.1 Problem

If the analyze request is retried (e.g., user clicks "Analyze" twice), the Backend must avoid creating duplicate violations/evidence/declarations.

### 9.2 Strategy

1. **Guard on `processing_status`:** If inspection is already `PROCESSING`, reject the second request with `409 CONFLICT`.
2. **Replace-on-reanalysis:** If reanalyzing a `COMPLETED` inspection, delete previous AI-derived records (declarations, violations, evidence, legal_references, corrective_actions) within a single transaction before inserting new ones. Preserve the old data in the audit log if needed.
3. **Scan ID as idempotency key:** The `scan_id` sent to AI equals the inspection's `inspection_code`, which is unique. The AI should echo it back.

---

## 10. Health Check

### 10.1 Endpoint

| Property | Value |
|---|---|
| **Method** | `GET` |
| **Path** | `/health` |
| **Full URL** | `{AI_SERVICE_URL}/health` |

### 10.2 Expected Response

```json
{
  "status": "healthy"
}
```

### 10.3 Usage

- Called by Backend health endpoint to report AI service reachability.
- Timeout: 5 seconds.
- Failure does NOT make the Backend unhealthy — it makes the Backend report `ai_service: "unreachable"`.

---

## 11. Observability

### 11.1 Logging

The AI client MUST log:

| Event | Level | Data |
|---|---|---|
| Request sent | INFO | `scan_id`, image size, has metadata |
| Response received | INFO | `scan_id`, status code, response time |
| Validation success | DEBUG | `scan_id`, compliance_status |
| Validation failure | ERROR | `scan_id`, validation errors (truncated) |
| Retry attempt | WARNING | `scan_id`, attempt number, failure reason |
| Final failure | ERROR | `scan_id`, failure type, total attempts |
| Mock response | INFO | `scan_id`, mock scenario |

### 11.2 Metrics

The AI client SHOULD record:

- `ai_request_duration_seconds` — total time from request to validated response
- `ai_request_success_total` — count of successful AI calls
- `ai_request_failure_total` — count of failed AI calls (by failure type)

---

## 12. Class Interface

```python
class AIServiceClient:
    """HTTP client for the AI analysis service."""
    
    def __init__(
        self,
        base_url: str,           # from AI_SERVICE_URL
        mock_mode: bool = False, # from MOCK_AI
        connect_timeout: float = 5.0,
        read_timeout: float = 120.0,
        max_retries: int = 2,
    ): ...
    
    async def analyze(
        self,
        image_bytes: bytes,
        image_filename: str,
        image_mime_type: str,
        scan_id: str,
        metadata: dict | None = None,
    ) -> AIAnalyzeResponse:
        """
        Send image to AI for analysis.
        
        Returns: Validated AIAnalyzeResponse
        Raises: 
            AIServiceUnavailableError — connection/timeout failure
            AIResponseInvalidError — malformed or invalid response
            AIAnalysisError — AI returned success=false
        """
        ...
    
    async def health_check(self) -> bool:
        """Check if AI service is reachable. Returns True/False."""
        ...
```

---

## 13. Exception Hierarchy

```python
class AIClientError(Exception):
    """Base exception for AI client errors."""
    pass

class AIServiceUnavailableError(AIClientError):
    """AI service is unreachable (connection, timeout, DNS)."""
    pass

class AIResponseInvalidError(AIClientError):
    """AI returned malformed JSON or failed schema validation."""
    pass

class AIAnalysisError(AIClientError):
    """AI returned success=false with a structured error."""
    error_category: str
    error_detail: str
```

---

## 14. Architectural Boundaries

The AI client:
- ✅ Makes HTTP requests to the AI service
- ✅ Sends `multipart/form-data` with actual image files
- ✅ Validates responses against Pydantic models
- ✅ Returns typed results or raises typed exceptions
- ✅ Supports mock mode with contract-compliant responses
- ❌ Does NOT import AI Python modules
- ❌ Does NOT import PaddleOCR, ChromaDB, or any AI dependency
- ❌ Does NOT implement the Rule Engine
- ❌ Does NOT implement OCR, RAG, or LLM
- ❌ Does NOT determine legal applicability or compliance
- ❌ Does NOT invent legal rules or references

The AI service remains independently deployable. Backend communicates with it exclusively via HTTP.
