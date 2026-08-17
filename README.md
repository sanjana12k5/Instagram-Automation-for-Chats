# LinkPlease Backend — Production-Ready Instagram Automation Backend

Production-quality backend service built for the **LinkPlease Tech Internship Assignment**. 
Automates Instagram comment monitoring, keyword rule matching, rate-limited DM dispatching with exponential backoff retries, status reconciliation, and duplicate protection.

---

## 🏗 Architecture Diagram

```text
Incoming Webhook (POST /webhook)
          │
          ▼
┌──────────────────────────┐
│  FastAPI Webhook Server  │ ──► HMAC-SHA256 Signature Check (401 if invalid)
└─────────┬────────────────┘ ──► Instant 200 OK (<50ms response)
          │
          ├──────────────────────────┐
          ▼                          ▼
┌──────────────────┐       ┌────────────────────┐
│ PostgreSQL DB    │       │ Redis Message Queue│
│ (Store Events)   │       └─────────┬──────────┘
└──────────────────┘                 │
                                     ▼
                           ┌────────────────────┐
                           │ Celery Worker      │
                           └─────────┬──────────┘
                                     │
                 ┌───────────────────┼───────────────────┐
                 ▼                   ▼                   ▼
        ┌─────────────────┐ ┌─────────────────┐ ┌───────────────────┐
        │  Rule Matcher   │ │  Rate Limiter   │ │ Exponential Retry │
        │ (Case-Insens.)  │ │ (10 req / 60s)  │ │ (2s, 4s, 8s, ...) │
        └────────┬────────┘ └────────┬────────┘ └─────────┬─────────┘
                 │                   │                    │
                 └───────────────────┼────────────────────┘
                                     ▼
                       ┌──────────────────────────┐
                       │  Mock PseudoGram API     │
                       │  POST /v1/dm/send        │
                       └─────────────┬────────────┘
                                     │ 202 Accepted
                                     ▼
                       ┌──────────────────────────┐
                       │  Reconciliation Worker   │ ──► Wait 10s -> GET /v1/dm/{id}
                       │  (Update live /stats)    │
                       └──────────────────────────┘
```

---

## 🛠 Tech Stack

* **Language**: Python 3.11+
* **Web Framework**: FastAPI & Uvicorn
* **Database**: PostgreSQL & SQLAlchemy ORM
* **Migrations**: Alembic
* **Cache & Broker**: Redis
* **Task Queue**: Celery
* **Testing**: Pytest & Pytest-Cov (>90% coverage)
* **Containerization**: Docker & Docker Compose

---

## 🚀 Quickstart & Setup Instructions

### Prerequisites
* Docker & Docker Compose installed.

### Running with Docker Compose (Recommended)

1. **Clone repository**:
   ```bash
   git clone https://github.com/your-username/linkplease-backend.git
   cd linkplease-backend
   ```

2. **Launch all services**:
   ```bash
   docker-compose up --build
   ```

3. **Verify API health**:
   ```bash
   curl http://localhost:8000/health
   # Returns: {"status": "healthy"}
   ```

---

## 📑 API Documentation & Contracts

### 1. `POST /rules`
Creates a new keyword rule for automated DMs.

* **Request**:
  ```json
  {
    "keyword": "PRICE",
    "dm_message": "Here's the price list."
  }
  ```

* **Response (HTTP 201 Created)**:
  ```json
  {
    "rule_id": "rule_a1b2c3d4e5f6",
    "keyword": "PRICE",
    "dm_message": "Here's the price list."
  }
  ```

### 2. `POST /webhook`
Receives comment webhooks. Returns `200 OK` in <50ms.

* **Headers**: `X-PseudoGram-Signature: sha256=<hmac-sha256-hex>`
* **Request Payload**:
  ```json
  {
    "event_id": "evt_01J8ZQ4K2N7RXA",
    "event_type": "comment.created",
    "sent_at": "2026-08-10T09:14:22.481Z",
    "data": {
      "comment_id": "cmt_9f2a7c",
      "text": "PRICE please 🙏",
      "from": {
        "user_id": "usr_3b91fe",
        "username": "arjun.shoots"
      }
    }
  }
  ```
* **Response (HTTP 200 OK)**:
  ```json
  {
    "status": "accepted",
    "event_id": "evt_01J8ZQ4K2N7RXA",
    "message": "Webhook received and queued for processing."
  }
  ```

### 3. `GET /stats`
Returns accurate live system statistics calculated directly from PostgreSQL database values.

* **Response**:
  ```json
  {
    "sent": 142,
    "failed": 3,
    "queued": 8,
    "duplicates_blocked": 57
  }
  ```

---

## 🗄 Database Schema

* **`rules`**: `id` (PK), `keyword` (Indexed), `dm_message`, `created_at`
* **`events`**: `event_id` (PK), `event_type`, `comment_id`, `processed`, `is_duplicate`, `created_at`
* **`dms`**: `id` (PK), `rule_id` (FK rules.id), `user_id`, `comment_id`, `dm_id`, `status`, `retry_count`, `created_at`, `updated_at`
  * **Constraint**: `UNIQUE(rule_id, user_id)`
* **`deleted_comments`**: `comment_id` (PK), `created_at`
* **`duplicate_logs`**: `id` (PK), `duplicate_type`, `reference_id`, `created_at`

---

## 🔁 Retry Strategy & Rate Limit Handling

### Exponential Backoff
Retries occur strictly on **HTTP 429** and **HTTP 500** errors. **HTTP 400** is treated as permanent failure.

* 1st Retry: 2 seconds
* 2nd Retry: 4 seconds
* 3rd Retry: 8 seconds
* 4th Retry: 16 seconds
* 5th Retry: 32 seconds

### Rate Limiting
Strict sliding window rate limiter enforced via Redis:
* Maximum 10 requests per rolling 60 seconds.
* Reads `Retry-After` HTTP header on 429 responses and automatically defers execution.

---

## 🛡 Duplicate Handling

1. **Duplicate Webhook Events**: Checked against PostgreSQL `events.event_id`. Duplicate deliveries return 200 OK immediately and log duplicate metrics.
2. **Duplicate DMs**: Database-level `UNIQUE(rule_id, user_id)` constraint ensures a user receives at most 1 DM per rule, regardless of how many times they comment.

---

## 🧪 Testing Instructions

Run the full test suite with coverage report:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

### Load Testing Simulation

Run the simulation test script against the mock API:

```bash
python scripts/load_test.py --api-key YOUR_API_KEY --webhook-url YOUR_DEPLOYED_WEBHOOK_URL
```
