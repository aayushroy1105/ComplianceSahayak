# Backend API Contract (Frontend ↔ Backend)

**Project:** SIH 2026 — PS 26034  
**Version:** 1.0  
**Status:** DESIGN FREEZE

This document defines the REST API exposed by the Backend to the Frontend.

Frontend communicates ONLY with Backend. Frontend never talks directly to AI or Database.

---

## Conventions

- **Base URL:** `/api/v1`
- **Content-Type:** `application/json` unless otherwise stated (file uploads use `multipart/form-data`)
- **Authentication:** JWT Bearer token in `Authorization: Bearer <token>` header
- **Pagination:** `?page=1&page_size=20` (defaults: page=1, page_size=20, max page_size=100)
- **Timestamps:** ISO 8601 with timezone (`2026-09-05T22:00:00+05:30`)
- **IDs:** UUIDs for all resource identifiers except human-readable `inspection_code`

---

## Standard Error Response

All errors follow this structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable error description",
    "details": {}
  }
}
```

| Error Code | HTTP Status | Description |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Request validation failed |
| `AUTHENTICATION_FAILED` | 401 | Missing or invalid credentials |
| `FORBIDDEN` | 403 | Insufficient role/permissions |
| `NOT_FOUND` | 404 | Resource not found |
| `CONFLICT` | 409 | Duplicate or conflicting state |
| `INVALID_IMAGE` | 422 | Image validation failed |
| `FILE_TOO_LARGE` | 413 | Upload exceeds size limit |
| `UNSUPPORTED_FILE_TYPE` | 422 | File type not allowed |
| `AI_SERVICE_UNAVAILABLE` | 503 | AI service unreachable |
| `AI_RESPONSE_INVALID` | 502 | AI returned malformed response |
| `REPORT_GENERATION_FAILED` | 500 | Report could not be generated |
| `INTERNAL_ERROR` | 500 | Unexpected server error |

---

## 1. Health

### GET /api/v1/health

**Authentication:** None  
**Role:** Any

**Response (200):**
```json
{
  "status": "healthy",
  "database": "connected",
  "ai_service": "reachable",
  "timestamp": "2026-09-05T22:00:00+05:30"
}
```

**Notes:**
- Basic liveness does NOT depend on AI service. If AI is unreachable, the health endpoint still returns 200 but marks `ai_service: "unreachable"`.

---

## 2. Authentication

### POST /api/v1/auth/register

**Authentication:** None  
**Role:** Any

**Request:**
```json
{
  "name": "Raghav Sharma",
  "email": "raghav@example.com",
  "password": "securepassword123"
}
```

**Response (201):**
```json
{
  "id": "uuid",
  "name": "Raghav Sharma",
  "email": "raghav@example.com",
  "role": "USER",
  "created_at": "2026-09-05T22:00:00+05:30"
}
```

**Errors:** `VALIDATION_ERROR` (422), `CONFLICT` (409 — email already exists)

---

### POST /api/v1/auth/login

**Authentication:** None  
**Role:** Any

**Request:**
```json
{
  "email": "raghav@example.com",
  "password": "securepassword123"
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "uuid",
    "name": "Raghav Sharma",
    "email": "raghav@example.com",
    "role": "USER"
  }
}
```

**Errors:** `AUTHENTICATION_FAILED` (401)

---

## 3. Users

### GET /api/v1/users/me

**Authentication:** Required  
**Role:** Any authenticated user

**Response (200):**
```json
{
  "id": "uuid",
  "name": "Raghav Sharma",
  "email": "raghav@example.com",
  "role": "USER",
  "created_at": "2026-09-05T22:00:00+05:30",
  "officer_profile": null
}
```

If the user is an officer, `officer_profile` contains:
```json
{
  "officer_id": "uuid",
  "badge_number": "OFF-001",
  "department": "Legal Metrology",
  "jurisdiction": "Mumbai"
}
```

**Errors:** `AUTHENTICATION_FAILED` (401)

---

## 4. Inspections

### POST /api/v1/inspections

**Authentication:** Required  
**Role:** `USER`, `OFFICER`, `ADMIN`  
**Content-Type:** `multipart/form-data`

Create a new inspection with image upload.

**Request Fields:**

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | `file` | Yes | Package image (JPEG, PNG, WebP. Max 10 MB) |
| `image_type` | `string` | No | `FRONT`, `BACK`, `SIDE`, `LABEL`, etc. Default: `FRONT` |
| `latitude` | `float` | No | GPS latitude |
| `longitude` | `float` | No | GPS longitude |
| `location_text` | `string` | No | Human-readable location |
| `inspection_date` | `string` | No | ISO 8601 timestamp. Default: now |
| `officer_notes` | `string` | No | Initial officer observations |

**Response (201):**
```json
{
  "id": "uuid",
  "inspection_code": "INS-2026-000001",
  "processing_status": "PENDING",
  "compliance_status": null,
  "review_status": "NOT_REQUIRED",
  "image": {
    "id": "uuid",
    "image_type": "FRONT",
    "original_filename": "package.jpg",
    "uploaded_at": "2026-09-05T22:00:00+05:30"
  },
  "latitude": 19.076,
  "longitude": 72.8777,
  "location_text": "Mumbai, Maharashtra",
  "created_at": "2026-09-05T22:00:00+05:30"
}
```

**Errors:** `AUTHENTICATION_FAILED` (401), `VALIDATION_ERROR` (422), `INVALID_IMAGE` (422), `FILE_TOO_LARGE` (413), `UNSUPPORTED_FILE_TYPE` (422)

**Notes:**
- Inspection is created with `processing_status = PENDING`.
- The image is validated and stored.
- AI analysis is NOT triggered automatically — use the `/analyze` endpoint.

---

### GET /api/v1/inspections

**Authentication:** Required  
**Role:** `USER` (own inspections only), `OFFICER`/`ADMIN` (all inspections)

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `page` | `int` | Page number (default: 1) |
| `page_size` | `int` | Items per page (default: 20, max: 100) |
| `compliance_status` | `string` | Filter: `COMPLIANT`, `NON_COMPLIANT`, `INCONCLUSIVE` |
| `processing_status` | `string` | Filter: `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED` |
| `manufacturer` | `string` | Filter by manufacturer name (partial match) |
| `date_from` | `string` | Filter: inspections on or after this date (ISO 8601) |
| `date_to` | `string` | Filter: inspections on or before this date (ISO 8601) |
| `sort_by` | `string` | Sort field: `created_at`, `inspection_date`, `compliance_status` (default: `created_at`) |
| `sort_order` | `string` | `asc` or `desc` (default: `desc`) |

**Response (200):**
```json
{
  "items": [
    {
      "id": "uuid",
      "inspection_code": "INS-2026-000001",
      "processing_status": "COMPLETED",
      "compliance_status": "NON_COMPLIANT",
      "review_status": "PENDING",
      "product_name_ai": "Sample Biscuits",
      "product_category_ai": "food",
      "manufacturer_name": "ABC Foods Pvt Ltd",
      "violation_count": 2,
      "latitude": 19.076,
      "longitude": 72.8777,
      "location_text": "Mumbai",
      "inspection_date": "2026-09-05T22:00:00+05:30",
      "created_at": "2026-09-05T22:00:00+05:30"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 42,
    "total_pages": 3
  }
}
```

**Errors:** `AUTHENTICATION_FAILED` (401)

---

### GET /api/v1/inspections/{inspection_id}

**Authentication:** Required  
**Role:** `USER` (own inspections only), `OFFICER`/`ADMIN` (all inspections)

**Path Parameters:**
- `inspection_id` — UUID or `inspection_code` (e.g., `INS-2026-000001`)

**Response (200):**
```json
{
  "id": "uuid",
  "inspection_code": "INS-2026-000001",
  "processing_status": "COMPLETED",
  "compliance_status": "NON_COMPLIANT",
  "review_status": "PENDING",
  "review_required": true,
  "review_reason": "OCR_UNCERTAIN",

  "product": {
    "product_name": "Sample Cosmetics",
    "product_category": "cosmetic",
    "classification_confidence": 0.92
  },

  "package_context": {
    "package_context": "retail",
    "context_confidence": 0.90,
    "relevant_metadata": {}
  },

  "applicability": {
    "status": "DETERMINED",
    "applicable_rule_ids": ["LM-007", "LM-010"]
  },

  "compliance": {
    "status": "NON_COMPLIANT"
  },

  "declarations": [
    {
      "id": "uuid",
      "field_name": "NET_QUANTITY",
      "raw_value": "",
      "normalized_value": null,
      "confidence": 0.0,
      "source_image_id": "uuid",
      "bounding_box": null,
      "extraction_status": "MISSING"
    }
  ],

  "violations": [
    {
      "id": "uuid",
      "violation_code": "MISSING_QUANTITY",
      "rule_id": "LM-010",
      "rule_version": "1.0",
      "severity": "HIGH",
      "description": "Net quantity is not declared on the package.",
      "confidence": 0.95,
      "evidence_references": ["EVID_001"],
      "status": "OPEN"
    }
  ],

  "evidence": [
    {
      "id": "uuid",
      "evidence_id_ai": "EVID_001",
      "image_id": "uuid",
      "evidence_type": "MISSING_FIELD",
      "ocr_text": null,
      "bounding_box": null,
      "declaration_reference": "NET_QUANTITY",
      "rule_id": "LM-010",
      "description": "System failed to find any valid quantity declaration."
    }
  ],

  "legal_references": [
    {
      "id": "uuid",
      "rule_id": "LM-010",
      "rule_number": "Rule 11",
      "sub_rule": "1(a)",
      "schedule": null,
      "source_document": "1(1).pdf",
      "legal_version": "2011",
      "rule_version": "1.0"
    }
  ],

  "corrective_actions": [
    {
      "id": "uuid",
      "violation_reference": "MISSING_QUANTITY",
      "action_text": "Add a clear net quantity declaration on the principal display panel.",
      "status": "GENERATED"
    }
  ],

  "images": [
    {
      "id": "uuid",
      "image_type": "FRONT",
      "original_filename": "package.jpg",
      "mime_type": "image/jpeg",
      "file_size": 245000,
      "uploaded_at": "2026-09-05T22:00:00+05:30"
    }
  ],

  "model_info": {
    "ocr_version": "v1",
    "classification_model_version": "v1",
    "embedding_model_version": "v1",
    "llm_version": "v1",
    "rag_version": "v1",
    "rule_engine_version": "v1",
    "legal_corpus_version": "v1"
  },

  "manufacturer": {
    "id": "uuid",
    "name": "ABC Foods Pvt Ltd"
  },

  "officer_notes": null,
  "latitude": 19.076,
  "longitude": 72.8777,
  "location_text": "Mumbai, Maharashtra",
  "inspection_date": "2026-09-05T22:00:00+05:30",
  "created_at": "2026-09-05T22:00:00+05:30",
  "updated_at": "2026-09-05T22:01:00+05:30"
}
```

**Errors:** `AUTHENTICATION_FAILED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404)

---

### POST /api/v1/inspections/{inspection_id}/analyze

**Authentication:** Required  
**Role:** `USER`, `OFFICER`, `ADMIN`

Triggers AI analysis for the inspection. Sends the image to the AI service, validates the response, persists the result.

**Path Parameters:**
- `inspection_id` — UUID or inspection_code

**Request:** Empty body (image is already uploaded).

**Response (200):**

Returns the updated inspection detail (same schema as `GET /api/v1/inspections/{inspection_id}`).

**Status Transitions on Success:**
- `processing_status`: `PENDING` → `PROCESSING` → `COMPLETED`
- `compliance_status`: `NULL` → `COMPLIANT` | `NON_COMPLIANT` | `INCONCLUSIVE`
- `review_status`: `NOT_REQUIRED` or `PENDING` (based on `review_required`)

**Errors:**
| Code | Status | Condition |
|---|---|---|
| `NOT_FOUND` | 404 | Inspection not found |
| `CONFLICT` | 409 | Inspection is already being processed |
| `AI_SERVICE_UNAVAILABLE` | 503 | AI service unreachable or timed out |
| `AI_RESPONSE_INVALID` | 502 | AI returned malformed response |
| `INTERNAL_ERROR` | 500 | Unexpected failure |

**Notes:**
- If the AI returns `success: false`, the `processing_status` is set to `FAILED` and the error is stored.
- If LLM fails but Rule Engine succeeded, the compliance result IS preserved (see AI contract Example E). `processing_status = COMPLETED`, corrective actions may be empty.
- Re-analysis of a `COMPLETED` inspection replaces the previous result (new declarations, violations, evidence are created; old ones remain in audit trail).

---

### POST /api/v1/inspections/{inspection_id}/images

**Authentication:** Required  
**Role:** `USER`, `OFFICER`, `ADMIN`  
**Content-Type:** `multipart/form-data`

Upload additional images to an existing inspection.

**Request Fields:**

| Field | Type | Required | Description |
|---|---|---|---|
| `image` | `file` | Yes | Package image (JPEG, PNG, WebP. Max 10 MB) |
| `image_type` | `string` | No | Default: `OTHER` |

**Response (201):**
```json
{
  "id": "uuid",
  "inspection_id": "uuid",
  "image_type": "BACK",
  "original_filename": "package_back.jpg",
  "mime_type": "image/jpeg",
  "file_size": 180000,
  "uploaded_at": "2026-09-05T22:01:00+05:30"
}
```

**Errors:** `NOT_FOUND` (404), `INVALID_IMAGE` (422), `FILE_TOO_LARGE` (413)

---

### GET /api/v1/inspections/{inspection_id}/violations

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

**Response (200):**
```json
{
  "inspection_id": "uuid",
  "inspection_code": "INS-2026-000001",
  "compliance_status": "NON_COMPLIANT",
  "violations": [
    {
      "id": "uuid",
      "violation_code": "MISSING_QUANTITY",
      "rule_id": "LM-010",
      "rule_version": "1.0",
      "severity": "HIGH",
      "description": "Net quantity is not declared on the package.",
      "confidence": 0.95,
      "evidence_references": ["EVID_001"],
      "status": "OPEN",
      "legal_references": [
        {
          "rule_id": "LM-010",
          "rule_number": "Rule 11",
          "sub_rule": "1(a)",
          "source_document": "1(1).pdf"
        }
      ],
      "corrective_action": {
        "action_text": "Add a clear net quantity declaration on the principal display panel.",
        "status": "GENERATED"
      }
    }
  ]
}
```

**Errors:** `NOT_FOUND` (404)

---

### GET /api/v1/inspections/{inspection_id}/evidence

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

**Response (200):**
```json
{
  "inspection_id": "uuid",
  "inspection_code": "INS-2026-000001",
  "evidence": [
    {
      "id": "uuid",
      "evidence_id_ai": "EVID_001",
      "image_id": "uuid",
      "evidence_type": "MISSING_FIELD",
      "ocr_text": null,
      "bounding_box": null,
      "declaration_reference": "NET_QUANTITY",
      "rule_id": "LM-010",
      "description": "System failed to find any valid quantity declaration."
    }
  ]
}
```

**Errors:** `NOT_FOUND` (404)

---

### GET /api/v1/inspections/{inspection_id}/declarations

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

**Response (200):**
```json
{
  "inspection_id": "uuid",
  "inspection_code": "INS-2026-000001",
  "declarations": [
    {
      "id": "uuid",
      "field_name": "MRP",
      "raw_value": "Rs. 50",
      "normalized_value": "50.00 INR",
      "confidence": 0.99,
      "source_image_id": "uuid",
      "bounding_box": [10.5, 20.2, 100.0, 30.0],
      "extraction_status": "FOUND"
    },
    {
      "id": "uuid",
      "field_name": "NET_QUANTITY",
      "raw_value": "",
      "normalized_value": null,
      "confidence": 0.0,
      "source_image_id": null,
      "bounding_box": null,
      "extraction_status": "MISSING"
    }
  ]
}
```

**Errors:** `NOT_FOUND` (404)

---

### PATCH /api/v1/inspections/{inspection_id}/review

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

Officer reviews an AI-analyzed inspection.

**Request:**
```json
{
  "review_status": "CONFIRMED",
  "officer_notes": "Verified: net quantity is indeed missing from all visible package surfaces."
}
```

**Allowed `review_status` values:** `REVIEWED`, `CONFIRMED`, `REJECTED`

**Response (200):**

Returns the updated inspection detail.

**Errors:** `NOT_FOUND` (404), `FORBIDDEN` (403), `CONFLICT` (409 — inspection not yet analyzed)

---

## 5. Reports

### POST /api/v1/inspections/{inspection_id}/report

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

Generate an inspection report from persisted data.

**Request:**
```json
{
  "report_type": "INSPECTION"
}
```

**Response (201):**
```json
{
  "id": "uuid",
  "inspection_id": "uuid",
  "inspection_code": "INS-2026-000001",
  "report_type": "INSPECTION",
  "version": 1,
  "generated_at": "2026-09-05T22:05:00+05:30",
  "download_url": "/api/v1/inspections/uuid/report/download"
}
```

**Errors:** `NOT_FOUND` (404), `FORBIDDEN` (403), `CONFLICT` (409 — no AI result to report on), `REPORT_GENERATION_FAILED` (500)

**Notes:**
- Report is generated from stored inspection data. AI is never re-invoked.
- Multiple generations produce versioned reports.

---

### GET /api/v1/inspections/{inspection_id}/report

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

Get report metadata. Use the `download_url` to retrieve the file.

**Response (200):**
```json
{
  "id": "uuid",
  "inspection_code": "INS-2026-000001",
  "report_type": "INSPECTION",
  "version": 1,
  "generated_at": "2026-09-05T22:05:00+05:30",
  "download_url": "/api/v1/inspections/uuid/report/download"
}
```

**Errors:** `NOT_FOUND` (404 — no report generated yet)

---

### GET /api/v1/inspections/{inspection_id}/report/download

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

Download the generated report file.

**Response (200):** Binary file with appropriate `Content-Type` header (e.g., `application/pdf`).

**Errors:** `NOT_FOUND` (404)

---

## 6. Manufacturers

### GET /api/v1/manufacturers

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `page` | `int` | Page number |
| `page_size` | `int` | Items per page |
| `search` | `string` | Search by name (partial match) |

**Response (200):**
```json
{
  "items": [
    {
      "id": "uuid",
      "name": "ABC Foods Pvt Ltd",
      "normalized_name": "abc foods private limited",
      "total_inspections": 15,
      "total_violations": 11,
      "created_at": "2026-08-01T10:00:00+05:30"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 5,
    "total_pages": 1
  }
}
```

---

### GET /api/v1/manufacturers/{manufacturer_id}/history

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `page` | `int` | Page number |
| `page_size` | `int` | Items per page |

**Response (200):**
```json
{
  "manufacturer": {
    "id": "uuid",
    "name": "ABC Foods Pvt Ltd",
    "normalized_name": "abc foods private limited"
  },
  "summary": {
    "total_inspections": 15,
    "total_violations": 11,
    "repeat_violations": 7,
    "most_frequent_violations": [
      {"violation_code": "MISSING_CONSUMER_CARE", "count": 5},
      {"violation_code": "INVALID_MRP", "count": 3},
      {"violation_code": "MISSING_QUANTITY", "count": 2}
    ]
  },
  "inspections": {
    "items": [
      {
        "id": "uuid",
        "inspection_code": "INS-2026-000010",
        "compliance_status": "NON_COMPLIANT",
        "violation_count": 2,
        "inspection_date": "2026-09-01T10:00:00+05:30"
      }
    ],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total_items": 15,
      "total_pages": 1
    }
  }
}
```

**Errors:** `NOT_FOUND` (404)

---

## 7. Analytics

### GET /api/v1/analytics/repeat-offenders

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `page` | `int` | Page number |
| `page_size` | `int` | Items per page |
| `min_violations` | `int` | Minimum violation count to qualify (default: 2) |

**Response (200):**
```json
{
  "items": [
    {
      "manufacturer": {
        "id": "uuid",
        "name": "ABC Foods Pvt Ltd"
      },
      "total_inspections": 15,
      "total_violations": 11,
      "repeat_violations": 7,
      "most_frequent_violations": [
        {"violation_code": "MISSING_CONSUMER_CARE", "count": 5},
        {"violation_code": "INVALID_MRP", "count": 3}
      ],
      "latest_inspection_date": "2026-09-05T10:00:00+05:30"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 3,
    "total_pages": 1
  }
}
```

**Notes:**
- A "repeat violation" means the same manufacturer has the same `violation_code` across 2+ separate inspections.
- This is computed by the Backend from database records, NOT by the AI.

---

### GET /api/v1/analytics/violations

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

Violation statistics across all inspections.

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `date_from` | `string` | Filter start date |
| `date_to` | `string` | Filter end date |

**Response (200):**
```json
{
  "total_inspections": 100,
  "total_compliant": 45,
  "total_non_compliant": 40,
  "total_inconclusive": 15,
  "violation_breakdown": [
    {"violation_code": "MISSING_MRP", "count": 25},
    {"violation_code": "MISSING_QUANTITY", "count": 18},
    {"violation_code": "MISSING_CONSUMER_CARE", "count": 15}
  ]
}
```

---

### GET /api/v1/analytics/geo

**Authentication:** Required  
**Role:** `OFFICER`, `ADMIN`

Geo-tagged inspection data for map display.

**Query Parameters:**

| Parameter | Type | Description |
|---|---|---|
| `date_from` | `string` | Filter start date |
| `date_to` | `string` | Filter end date |
| `compliance_status` | `string` | Filter by compliance status |

**Response (200):**
```json
{
  "inspections": [
    {
      "id": "uuid",
      "inspection_code": "INS-2026-000001",
      "latitude": 19.076,
      "longitude": 72.8777,
      "location_text": "Mumbai",
      "compliance_status": "NON_COMPLIANT",
      "violation_count": 2,
      "manufacturer_name": "ABC Foods Pvt Ltd",
      "inspection_date": "2026-09-05T10:00:00+05:30"
    }
  ]
}
```

**Notes:**
- Only returns inspections with non-null latitude/longitude.
- No pagination (returns all geo-tagged inspections within filters). Frontend can paginate map markers client-side.
- Location is metadata only — it does NOT affect compliance determination.

---

## 8. Images

### GET /api/v1/inspections/{inspection_id}/images/{image_id}

**Authentication:** Required  
**Role:** `USER` (own), `OFFICER`/`ADMIN` (all)

Serve the inspection image file.

**Response (200):** Binary file with appropriate `Content-Type` header.

**Errors:** `NOT_FOUND` (404)

---

## Summary of Endpoints

| Method | Path | Auth | Role | Description |
|---|---|---|---|---|
| GET | `/api/v1/health` | No | Any | Health check |
| POST | `/api/v1/auth/register` | No | Any | Register user |
| POST | `/api/v1/auth/login` | No | Any | Login |
| GET | `/api/v1/users/me` | Yes | Any | Current user profile |
| POST | `/api/v1/inspections` | Yes | Any | Create inspection + upload image |
| GET | `/api/v1/inspections` | Yes | Any | List inspections (paginated) |
| GET | `/api/v1/inspections/{id}` | Yes | Any | Inspection detail (full AI result) |
| POST | `/api/v1/inspections/{id}/analyze` | Yes | Any | Trigger AI analysis |
| POST | `/api/v1/inspections/{id}/images` | Yes | Any | Upload additional images |
| GET | `/api/v1/inspections/{id}/violations` | Yes | Any | Violations for inspection |
| GET | `/api/v1/inspections/{id}/evidence` | Yes | Any | Evidence chain for inspection |
| GET | `/api/v1/inspections/{id}/declarations` | Yes | Any | Extracted declarations |
| PATCH | `/api/v1/inspections/{id}/review` | Yes | Officer+ | Officer review |
| POST | `/api/v1/inspections/{id}/report` | Yes | Officer+ | Generate report |
| GET | `/api/v1/inspections/{id}/report` | Yes | Any | Report metadata |
| GET | `/api/v1/inspections/{id}/report/download` | Yes | Any | Download report file |
| GET | `/api/v1/inspections/{id}/images/{img_id}` | Yes | Any | Serve image file |
| GET | `/api/v1/manufacturers` | Yes | Officer+ | List manufacturers |
| GET | `/api/v1/manufacturers/{id}/history` | Yes | Officer+ | Manufacturer history |
| GET | `/api/v1/analytics/repeat-offenders` | Yes | Officer+ | Repeat offender data |
| GET | `/api/v1/analytics/violations` | Yes | Officer+ | Violation statistics |
| GET | `/api/v1/analytics/geo` | Yes | Officer+ | Geo-tagged inspections |
