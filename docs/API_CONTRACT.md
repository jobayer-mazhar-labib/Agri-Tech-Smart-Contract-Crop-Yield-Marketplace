# Agri-Tech shared API contract (v1)

This is the single agreement between the four modules. The backend in `backend/` implements exactly this; the mobile app and web portal call exactly this. If something here needs to change, change this file and tell the whole team **before** changing code.

- Machine-readable version: [`openapi.yaml`](openapi.yaml), generated from the backend code. Live Swagger UI: `http://localhost:8000/api/docs/`.
- Base URL: `http://<host>:8000/api/v1` (Android emulator reaches the PC's localhost at `http://10.0.2.2:8000/api/v1`).
- All bodies are JSON (`Content-Type: application/json`) except photo upload, which is `multipart/form-data`.
- All URLs end with a trailing slash.

> **Simulation notice.** The escrow ledger is simulated. No real money is held, moved or released, and no payment gateway is connected. The hash-chained audit trail gives tamper-evidence inside one database; it is not a blockchain and there is no on-chain smart contract.

## 1. Conventions

### 1.1 Naming and types

| Thing | Field name | Type / format | Example |
|---|---|---|---|
| User ID | `id`, `agent_id`, `buyer_id` | integer | `7` |
| Agent ID | same as the agent's user ID | integer | `7` |
| Batch ID (server) | `id`, `batch_id` | UUID string | `"3f0c…"` |
| Batch ID (phone) | `client_uuid` | UUID v4 string, generated on the phone | |
| Batch code (human) | `batch_code` | `BAT-YYYYMMDD-XXXXXXXX` | `BAT-20261113-7F3A9C1B` |
| Crop name | `crop_name` | string 2–80, stored trimmed in Title Case | `"Tomato"` |
| Quantity | `quantity_kg`, `available_quantity_kg` | decimal **string**, 2 places, kilograms | `"500.00"` |
| Price | `price_per_kg`, `unit_price`, `total_amount`, `amount` | decimal **string**, 2 places, BDT | `"42.50"` |
| Harvest date | `harvest_date` | `YYYY-MM-DD`, not in the future | `"2026-11-10"` |
| GPS | `latitude`, `longitude` | decimal string, 6 places, or both `null` | `"24.848100"` |
| Region | `region` | string ≤100, Title Case | `"Bogura"` |
| Image URL | `image_url` | absolute URL | |
| Grade | `grade` | `"A"`, `"B"`, `"DISCARD"` or `null` | |
| Confidence | `grade_confidence`, `confidence` | number 0.0–1.0, or `null` for manual grades | `0.93` |
| Listing ID | `id`, `listing_id` | UUID | |
| Order ID | `id`, `order_id` | UUID | |
| Order code | `order_code` | `ORD-YYYYMMDD-XXXXXXXX` | |
| Escrow ID | `id`, `escrow_id` | UUID | |
| Timestamps | `*_at` | ISO-8601 with offset | `"2026-11-13T00:33:10.123456+06:00"` |

Money and quantities are strings on purpose: floating-point numbers cannot represent `0.10` exactly. Parse them with a decimal type, or only for display.

### 1.2 Authentication

JWT (JSON Web Token). Log in once, then send the access token on every request:

```
Authorization: Bearer <access token>
```

| Token | Lifetime | Use |
|---|---|---|
| `access` | 30 minutes | every API call |
| `refresh` | 14 days | `POST /auth/refresh/` to get a new access token |

When a call returns `401` with code `token_not_valid`: refresh once and retry; if the refresh also fails, log the user out.

### 1.3 Roles

| Role | Value | Can |
|---|---|---|
| Administrator | `admin` | approve agents, see everything, grade manually, publish/withdraw listings, mark orders delivered, read audit trail and analytics |
| Buyer | `buyer` | browse marketplace, place/cancel own orders, confirm delivery, see own escrow |
| Field agent | `agent` | register own batches and photos (only when `approved`), browse marketplace |

Administrators are created with `python manage.py createsuperuser`, never through the API.

### 1.4 Error format

Every error from every endpoint has this shape:

```json
{"error": {"code": "validation_error", "message": "quantity_kg: Only 200.00 kg is available.", "details": {"quantity_kg": ["Only 200.00 kg is available."]}}}
```

`message` is one sentence that can be shown to the user. `details` is `null` except for validation errors, where it maps field name → list of messages.

| HTTP | `code` | Meaning |
|---|---|---|
| 400 | `validation_error` | a field is missing or invalid |
| 401 | `not_authenticated`, `token_not_valid`, `no_active_account` | missing/expired token, or wrong username/password |
| 403 | `permission_denied`, `agent_not_approved` | role not allowed |
| 404 | `not_found` | does not exist, **or belongs to someone else** |
| 405 | `method_not_allowed` | |
| 409 | `batch_locked`, `photo_limit_reached`, `no_photos`, `ai_disabled`, `not_eligible`, `already_listed`, `listing_unavailable`, `invalid_listing_state`, `invalid_order_state`, `invalid_escrow_transition`, `invalid_agent_transition` | valid request, wrong state |
| 429 | `throttled` | too many login/registration attempts |

### 1.5 Lists: pagination, search, sorting

Every list endpoint returns:

```json
{"count": 57, "next": "http://…?page=2", "previous": null, "results": [ … ]}
```

Query parameters: `page` (from 1), `page_size` (default 20, max 100), `search`, `ordering` (prefix `-` for descending).

## 2. Authentication and profile

### POST `/auth/login/` — public
Request: `{"username": "demo_agent", "password": "…"}`

`200`:
```json
{"access": "eyJ…", "refresh": "eyJ…",
 "user": {"id": 3, "username": "demo_agent", "email": "", "full_name": "Demo Field Agent", "phone": "",
          "organization": "", "role": "agent",
          "agent_profile": {"region": "Bogura", "approval_status": "approved", "review_note": "", "reviewed_at": null},
          "date_joined": "2026-11-13T00:10:00+06:00"}}
```
`agent_profile` is `null` for buyers and admins. Wrong credentials or inactive account → `401 no_active_account`. Limit: 20 attempts per minute per IP.

### POST `/auth/refresh/` — public
Request `{"refresh": "…"}` → `200 {"access": "…"}`. Invalid/expired → `401 token_not_valid`.

### POST `/auth/register/` — public
```json
{"username": "rahim", "password": "min 8 chars, not common, not all digits", "role": "buyer",
 "full_name": "Rahim Uddin", "email": "", "phone": "", "organization": "", "region": "Bogura"}
```
`role` is `buyer` or `agent` only. `region` is required when `role` is `agent`. → `201` user object (same shape as `user` above). New agents have `approval_status: "pending"`.

### GET, PATCH `/auth/me/` — any logged-in user
PATCH accepts `full_name`, `email`, `phone`, `organization`. `username` and `role` cannot be changed.

## 3. Agent approval — admin only

Agent object:
```json
{"id": 3, "username": "demo_agent", "email": "", "full_name": "Demo Field Agent", "phone": "", "region": "Bogura",
 "approval_status": "approved", "review_note": "", "reviewed_at": null, "batch_count": 6, "date_joined": "…"}
```

| Method | URL | Notes |
|---|---|---|
| GET | `/agents/` | filters: `approval_status`, `search` (username, name, region) |
| GET | `/agents/{id}/` | |
| POST | `/agents/{id}/approve/` | from `pending`, `rejected` or `suspended` |
| POST | `/agents/{id}/reject/` | from `pending` |
| POST | `/agents/{id}/suspend/` | from `approved` |

Optional body for the three actions: `{"note": "reason, ≤255 chars"}`. Response: updated agent. Wrong starting status → `409 invalid_agent_transition`.

`approval_status` values: `pending`, `approved`, `rejected`, `suspended`. Only `approved` agents can create batches, and only their batches can be listed.

## 4. Crop batches — agent (own batches) and admin (all)

Batch object:
```json
{"id": "3f0c2c1e-…", "client_uuid": "9b2e…", "batch_code": "BAT-20261113-7F3A9C1B",
 "agent_id": 3, "agent_name": "Demo Field Agent",
 "crop_name": "Tomato", "quantity_kg": "500.00", "price_per_kg": "42.50", "harvest_date": "2026-11-10",
 "latitude": "24.848100", "longitude": "89.373000", "region": "Bogura", "notes": "",
 "grade": "A", "grade_confidence": 0.93, "grading_status": "graded",
 "photos": [{"id": "…", "client_uuid": "…", "image_url": "http://…/media/batches/…/….jpg", "captured_at": null, "created_at": "…"}],
 "gradings": [{"id": 12, "photo_id": "…", "source": "model", "status": "success", "predicted_class": "Tomato___healthy",
               "grade": "A", "confidence": 0.93, "model_version": "mobilenetv2-pv38-20261120-ab12cd34",
               "error_message": "", "note": "", "created_at": "…"}],
 "listing_id": null, "listing_status": null,
 "recorded_at": "2026-11-12T16:02:00+06:00", "created_at": "…", "updated_at": "…"}
```

`grading_status`: `pending` (no result yet / AI disabled), `graded`, `failed` (AI error; batch and photos are safe, retry with `/grade/`).

| Method | URL | Role | Notes |
|---|---|---|---|
| GET | `/batches/` | agent, admin | filters: `crop_name`, `region`, `grade`, `grading_status`, `is_listed`, `updated_since` (ISO datetime), `agent` (admin); `search`; `ordering`: `created_at`, `updated_at`, `harvest_date`, `price_per_kg` |
| POST | `/batches/` | approved agent | **idempotent**, see §9 |
| GET | `/batches/{id}/` | owner, admin | |
| PATCH | `/batches/{id}/` | owner, admin | any writable field except `client_uuid`; `409 batch_locked` once listed |
| DELETE | `/batches/{id}/` | owner, admin | `204`; `409 batch_locked` once listed |
| POST | `/batches/{id}/photos/` | owner, admin | multipart, **idempotent** |
| DELETE | `/batches/{id}/photos/{photo_id}/` | owner, admin | `204` (also if already deleted) |
| POST | `/batches/{id}/grade/` | owner, admin | retry AI grading for ungraded photos |
| POST | `/batches/{id}/manual-grade/` | admin | `{"grade": "A"|"B"|"DISCARD", "note": ""}` |
| POST | `/batches/{id}/publish/` | admin | creates the marketplace listing |

### POST `/batches/` request
```json
{"client_uuid": "9b2e6f0a-…", "crop_name": "tomato", "quantity_kg": "500.00", "price_per_kg": "42.50",
 "harvest_date": "2026-11-10", "latitude": "24.848100", "longitude": "89.373000",
 "region": "Bogura", "notes": "", "recorded_at": "2026-11-12T16:02:00+06:00"}
```
Required: `client_uuid`, `crop_name`, `quantity_kg` (> 0), `price_per_kg` (> 0), `harvest_date`. Optional: `latitude`+`longitude` (both or neither; −90…90 / −180…180), `region` (defaults to the agent's region), `notes` (≤500), `recorded_at`.

Responses: `201` new batch · `200` this `client_uuid` was already received, existing batch returned · `400` · `403 agent_not_approved`.

### POST `/batches/{id}/photos/` request (multipart/form-data)

| Part | Required | Rule |
|---|---|---|
| `image` | yes | JPEG, PNG or WEBP (checked from file content, not the name); ≤ 8 MB; each side 64–8000 px |
| `client_uuid` | yes | UUID generated on the phone for this photo |
| `captured_at` | no | ISO datetime |

At most 5 photos per batch (`409 photo_limit_reached`). Response is the **whole updated batch**: `201` new photo, `200` this photo was already uploaded. If AI grading is enabled it runs during this request, so the returned batch already carries `grade` and `grade_confidence` when it succeeded.

### Batch grade rules
1. A manual grade by an administrator overrides the model; `grade_confidence` is then `null` and the grading entry has `source: "manual"`.
2. Otherwise, with several photos, the **worst** grade wins (`DISCARD` > `B` > `A`) and the confidence is the lowest among the photos that produced it.

### Publish eligibility
Grade is `A` or `B`, at least one photo, agent is `approved`, not already listed. Otherwise `409 not_eligible` / `already_listed`. Publishing copies `price_per_kg` and `quantity_kg` into the listing and locks the batch.

## 5. Marketplace — any logged-in user

Listing object (flat; batch fields are included):
```json
{"id": "a71b…", "status": "active", "batch_id": "3f0c…", "batch_code": "BAT-…", "crop_name": "Tomato",
 "region": "Bogura", "harvest_date": "2026-11-10", "grade": "A", "grade_confidence": 0.93, "grade_source": "model",
 "price_per_kg": "42.50", "available_quantity_kg": "379.50", "total_quantity_kg": "500.00",
 "latitude": "24.848100", "longitude": "89.373000", "agent_name": "Demo Field Agent", "notes": "",
 "photos": [{"id": "…", "client_uuid": "…", "image_url": "http://…", "captured_at": null, "created_at": "…"}],
 "published_at": "…"}
```
`status`: `active`, `sold_out`, `withdrawn`. `grade_source`: `model` or `manual`.

| Method | URL | Notes |
|---|---|---|
| GET | `/marketplace/listings/` | only `active` listings. Filters: `search` (crop or region, partial), `crop_name`, `region`, `grade` (exact, case-insensitive), `min_price`, `max_price`. `ordering`: `price_per_kg`, `harvest_date`, `published_at`, `available_quantity_kg`. Admin only: `status=all|sold_out|withdrawn` |
| GET | `/marketplace/listings/{id}/` | `404` for non-active listings unless admin |
| GET | `/marketplace/listings/facets/` | `{"crops": [...], "regions": [...], "grades": ["A","B"], "min_price": "22.00", "max_price": "110.00"}` for filter drop-downs |
| POST | `/marketplace/listings/{id}/withdraw/` | admin; `active` → `withdrawn` |

## 6. Orders — buyer (own) and admin (all)

Order object:
```json
{"id": "c9d1…", "order_code": "ORD-20261113-5B1E9A20", "status": "placed",
 "listing_id": "a71b…", "batch_id": "3f0c…", "batch_code": "BAT-…", "crop_name": "Tomato", "region": "Bogura", "grade": "A",
 "buyer_id": 2, "buyer_name": "Demo Buyer", "quantity_kg": "120.50", "unit_price": "42.50", "total_amount": "5121.25",
 "delivery_address": "Kawran Bazar, Dhaka", "note": "", "escrow_id": "e2aa…", "escrow_state": "awaiting_delivery",
 "placed_at": "…", "delivered_at": null, "completed_at": null, "cancelled_at": null, "updated_at": "…"}
```

| Method | URL | Role | Effect |
|---|---|---|---|
| GET | `/orders/` | buyer, admin | filter `status`; `search` (order code, crop); `ordering`: `placed_at`, `total_amount` |
| POST | `/orders/` | buyer | place a bulk order |
| GET | `/orders/{id}/` | owner, admin | |
| POST | `/orders/{id}/mark-delivered/` | admin | `placed` → `delivered` |
| POST | `/orders/{id}/confirm-delivery/` | the buyer who placed it | `delivered` → `completed`, escrow released |
| POST | `/orders/{id}/cancel/` | owner, admin | only while `placed`; stock returned, escrow refunded |

### POST `/orders/` request
```json
{"listing_id": "a71b…", "quantity_kg": "120.50", "delivery_address": "Kawran Bazar, Dhaka", "note": "",
 "idempotency_key": "optional UUID generated by the client"}
```
- `quantity_kg` > 0 and ≤ the listing's `available_quantity_kg` (else `400` on `quantity_kg`).
- **The server computes** `unit_price` (the listing price) and `total_amount = quantity_kg × unit_price`, rounded half-up to 2 places. Any price or total sent by a client is ignored.
- Stock is deducted in the same database transaction with the listing row locked, so two buyers cannot both buy the last kilograms. When stock reaches 0 the listing becomes `sold_out`.
- `201` new order · `200` same `idempotency_key` re-sent, first order returned · `404` unknown listing · `409 listing_unavailable`.

Order status ↔ escrow state:

| Step | Order `status` | Escrow `state` |
|---|---|---|
| Buyer places order | `placed` | `created` → `awaiting_delivery` |
| Admin marks delivered | `delivered` | `delivered` |
| Buyer confirms | `completed` | `buyer_confirmed` → `released` |
| Cancelled (only from `placed`) | `cancelled` | `cancelled` |

Any other move → `409 invalid_order_state`.

## 7. Simulated escrow — buyer (own) and admin (all), read-only

Escrow states change **only** through the order endpoints above. There is no endpoint that edits an escrow or a ledger entry.

```json
{"id": "e2aa…", "order_id": "c9d1…", "order_code": "ORD-…", "order_status": "completed",
 "buyer_name": "Demo Buyer", "crop_name": "Tomato",
 "amount": "5121.25", "held_amount": "0.00", "currency": "BDT", "state": "released", "is_simulated": true,
 "entries": [
   {"id": 1, "entry_type": "open", "from_state": "", "to_state": "created", "amount": "0.00", "actor_name": "Demo Buyer", "note": "…", "audit_sequence": 14, "created_at": "…"},
   {"id": 2, "entry_type": "hold", "from_state": "created", "to_state": "awaiting_delivery", "amount": "5121.25", …},
   {"id": 3, "entry_type": "delivery", "from_state": "awaiting_delivery", "to_state": "delivered", "amount": "0.00", …},
   {"id": 4, "entry_type": "confirmation", "from_state": "delivered", "to_state": "buyer_confirmed", "amount": "0.00", …},
   {"id": 5, "entry_type": "release", "from_state": "buyer_confirmed", "to_state": "released", "amount": "5121.25", …}],
 "created_at": "…", "updated_at": "…"}
```

| Method | URL | Notes |
|---|---|---|
| GET | `/escrow/accounts/` | filters: `state`, `order` (order UUID); `search` (order code) |
| GET | `/escrow/accounts/{id}/` | |

Allowed transitions (everything else is rejected with `409 invalid_escrow_transition`):

```
created ──► awaiting_delivery ──► delivered ──► buyer_confirmed ──► released
   │               │
   └───────────────┴──► cancelled
```

`held_amount` equals `amount` while the state is `awaiting_delivery`, `delivered` or `buyer_confirmed`, otherwise `0.00`. Entry types: `open`, `hold`, `delivery`, `confirmation`, `release`, `refund`. Each entry's `audit_sequence` points at its record in the audit trail. "Disputed" is not implemented.

## 8. Audit trail — admin only

```json
{"sequence": 14, "timestamp": "2026-11-12T18:33:10.123456Z", "actor_id": 2, "actor_username": "demo_buyer",
 "action": "escrow.open", "entity_type": "escrow", "entity_id": "e2aa…",
 "payload": {"order_id": "c9d1…", "from_state": "", "to_state": "created", "amount": "0.00", "currency": "BDT", "simulated": true},
 "prev_hash": "9f2c…(64 hex)", "hash": "41ab…(64 hex)"}
```

| Method | URL | Notes |
|---|---|---|
| GET | `/audit/logs/` | filters: `action`, `entity_type`, `entity_id`, `actor_id`; `search`; newest first |
| GET | `/audit/logs/verify/` | recomputes the whole chain → `{"valid": true, "checked": 120, "first_invalid_sequence": null, "problem": null}` |

`problem` when invalid: `hash_mismatch` (a record was edited), `broken_link`, `sequence_gap` (a record was deleted), `truncated` (the newest records were deleted).

Actions recorded: `user.registered`, `agent.approve|reject|suspend`, `batch.created|updated|deleted|graded`, `listing.published|withdrawn`, `order.placed|delivered|completed|cancelled`, `escrow.open|hold|delivery|confirmation|release|refund`.

### Hash definition
```
hash = SHA-256( canonical_json )            (lower-case hex)
canonical_json = JSON object with exactly these keys, sorted alphabetically,
                 no whitespace (separators "," and ":"), ASCII-escaped:
  action, actor_id, entity_id, entity_type, payload, prev_hash, sequence, timestamp
timestamp = UTC, ISO-8601 with microseconds, e.g. "2026-11-12T18:33:10.123456+00:00"
prev_hash = hash of the record with sequence-1; for sequence 1 it is 64 zeros
```
A business change and its audit record are written in one database transaction: either both are saved or neither is.

## 9. Offline sync (mobile ↔ backend)

| Concept | Rule |
|---|---|
| Local ID | The phone creates a UUID v4 (`client_uuid`) for each batch and each photo at the moment the agent saves it. It is the primary key in the phone's SQLite database and never changes. |
| Server ID | The batch `id` returned by the server. The phone stores it as `server_id` next to the local row. |
| Idempotency | `POST /batches/` is unique on (agent, `client_uuid`); `POST /batches/{id}/photos/` on (batch, `client_uuid`). Re-sending returns `200` with the existing record instead of creating a second one. This is the duplicate prevention; the phone does not need to know whether an earlier attempt arrived. |
| Sync order | For each pending batch: 1) `POST /batches/` → save `server_id`; 2) upload each not-yet-uploaded photo; 3) mark the batch `synced`. Each step is saved locally as soon as it succeeds, so an interrupted sync resumes where it stopped. |
| Local `sync_status` | `pending` → `syncing` → `synced`, or `failed` (will retry) / `rejected` (server said `400`/`403`/`409`; needs the agent to fix it; not retried automatically). |
| Retry | Network errors, timeouts, `5xx`, `429`: keep `pending`, increase `retry_count`, retry on next trigger. Triggers: connectivity regained, app start/resume, after saving a batch, manual "Sync now", and a periodic timer while the app is open. `401`: refresh the token once, then retry; if refresh fails, stop and ask the agent to log in again (local data is kept). |
| Conflicts | The phone is the only writer of a batch until it is synced, and the server locks a batch once it is listed. So there are no two-way edit conflicts in v1: after sync, server values (grade, listing status) overwrite the local copy, and local edits to a synced batch are not supported. |
| Pulling updates | `GET /batches/?updated_since=<last pull time>` returns batches changed on the server (grades, listing status); the phone updates matching rows by `client_uuid`. |

## 10. AI integration (Django ↔ inference module)

The model runs **inside the Django process** as a Python module, not as a separate web service. Django calls it during photo upload.

```python
from agritech_ai.inference import CropGrader          # ai/agritech_ai/inference.py
grader = CropGrader(model_path)                        # loaded once, then reused
result = grader.predict_bytes(image_bytes)             # bytes of one JPEG/PNG/WEBP file
```

Response (a plain dict; Django validates it before saving):
```json
{"predicted_class": "Tomato___Early_blight", "grade": "B", "confidence": 0.8731, "model_version": "mobilenetv2-pv38-20261120-ab12cd34"}
```

| Field | Rule |
|---|---|
| `predicted_class` | one of the model's class names (PlantVillage folder names) |
| `grade` | `A`, `B` or `DISCARD`, from the rules in `ai/agritech_ai/grade_mapping.py` |
| `confidence` | softmax probability of the predicted class, 0.0–1.0, 4 decimals |
| `model_version` | string stored inside the checkpoint file |

Errors: the module raises `InvalidImageError` (bad image) or `FileNotFoundError` (no model file). Django catches **every** exception, stores a `failed` grading entry with the message, and keeps the batch and photo. Server settings: `AI_GRADER_BACKEND=disabled|torch`, `AI_MODEL_PATH`.

Grade rules (in order): confidence < 0.50 → `DISCARD`; severe disease → `DISCARD`; mild/moderate disease → `B`; healthy with confidence ≥ 0.80 → `A`; healthy below 0.80 → `B`.

**Limitation that every screen and report must respect:** the model classifies the health of a *leaf* from PlantVillage-style photos. It does not certify the commercial quality of harvested produce.

## 11. Analytics — admin only

GET `/analytics/summary/`:
```json
{"users": {"total": 6, "buyers": 2, "agents": 3, "admins": 1},
 "agents_by_status": {"pending": 1, "approved": 2, "rejected": 0, "suspended": 0},
 "batches": {"total": 7, "by_grade": {"A": 4, "B": 2, "DISCARD": 0, "ungraded": 1}},
 "listings": {"total": 6, "active": 5, "sold_out": 1, "withdrawn": 0},
 "orders": {"total": 3, "pending": 1, "by_status": {"placed": 1, "delivered": 0, "completed": 1, "cancelled": 1}, "total_value": "1500.00"},
 "escrow": {"is_simulated": true, "currency": "BDT",
            "by_state": {"created": 0, "awaiting_delivery": 1, "delivered": 0, "buyer_confirmed": 0, "released": 1, "cancelled": 1},
            "held": "500.00", "released": "1000.00", "refunded": "200.00"},
 "by_crop": [{"crop_name": "Rice", "batches": 1, "quantity_kg": "5000.00"}],
 "by_region": [{"region": "Dinajpur", "batches": 1, "quantity_kg": "5000.00"}],
 "sales_by_crop": [{"crop_name": "Tomato", "orders": 2, "quantity_kg": "150.00", "value": "1500.00"}]}
```
`orders.pending` = `placed` + `delivered`. `orders.total_value` and `sales_by_crop` exclude cancelled orders.

## 12. Other

- GET `/health/` — public → `{"status": "ok", "database": "ok"}` (`503` when the database is down).
- Security rules enforced by the backend: passwords are hashed (PBKDF2); users only ever receive their own batches/orders/escrow (others return `404`); uploads are verified as real images by content; all inputs are validated server-side regardless of what the client checked; secrets come from environment variables; CORS only allows the configured web origin.
