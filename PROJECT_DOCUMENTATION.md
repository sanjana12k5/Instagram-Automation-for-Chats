#  Project Documentation — LinkPlease Backend

**Production-Quality Instagram Comment Automation & DM Dispatch Backend**

---

## Table of Contents

1. [Executive Summary](#-executive-summary)
2. [PseudoGram API Specifications & Requirements](#-pseudogram-api-specifications--requirements)
   - [API Key Acquisition Flow](#api-key-acquisition-flow)
   - [Webhook Specifications & Cryptographic Security](#webhook-specifications--cryptographic-security)
   - [Core Stream Guarantees & Edge Cases](#core-stream-guarantees--edge-cases)
   - [Outbound DM Dispatch API Contract (`POST /v1/dm/send`)](#outbound-dm-dispatch-api-contract-post-v1dmsend)
   - [Status Reconciliation API Contract (`GET /v1/dm/{dm_id}`)](#status-reconciliation-api-contract-get-v1dmdm_id)
   - [Simulation & Ground Truth Verification API](#simulation--ground-truth-verification-api)
3. [System Architecture & Workflow](#-system-architecture--workflow)
   - [High-Level System Architecture Diagram](#high-level-system-architecture-diagram)
   - [End-to-End Execution Sequence Diagram](#end-to-end-execution-sequence-diagram)
4. [Tech Stack & Infrastructure](#-tech-stack--infrastructure)
5. [Data Model & Database Schema](#-data-model--database-schema)
   - [Entity Relationship Structure](#entity-relationship-structure)
   - [Database Tables Specification](#database-tables-specification)
6. [Core Services & Technical Implementation](#-core-services--technical-implementation)
   - [1. Sub-50ms Webhook Ingestion & HMAC Verification](#1-sub-50ms-webhook-ingestion--hmac-verification)
   - [2. Case-Insensitive Keyword Matching Engine](#2-case-insensitive-keyword-matching-engine)
   - [3. Redis Sliding-Window Rate Limiter](#3-redis-sliding-window-rate-limiter)
   - [4. Exponential Backoff Retry System](#4-exponential-backoff-retry-system)
   - [5. Status Reconciliation Worker](#5-status-reconciliation-worker)
   - [6. Multi-Layer Deduplication Engine](#6-multi-layer-deduplication-engine)
   - [7. Out-of-Order & Deleted Comment Event Handling](#7-out-of-order--deleted-comment-event-handling)
7. [Failure Mode Analysis & Engineering Limitations](#-failure-mode-analysis--engineering-limitations)
   - [1. Process Restarts During In-Memory Task Scheduling](#1-process-restarts-during-in-memory-task-scheduling)
   - [2. Microsecond High-Concurrency Duplicate Webhook Race Conditions](#2-microsecond-high-concurrency-duplicate-webhook-race-conditions)
   - [3. Redis Broker Volatile Queue Loss](#3-redis-broker-volatile-queue-loss)
   - [4. Database Connection Pool Exhaustion under Burst Spikes](#4-database-connection-pool-exhaustion-under-burst-spikes)
8. [Testing & Quality Assurance](#-testing--quality-assurance)
   - [Pytest Test Suite Execution (33 Passed, 84% Coverage)](#pytest-test-suite-execution-33-passed-84-coverage)
   - [Module-by-Module Test Breakdown](#module-by-module-test-breakdown)
   - [Load Testing & Simulation Tool](#load-testing--simulation-tool)
9. [Deployment & Quickstart Guide](#-deployment--quickstart-guide)
   - [1. Obtain API Key](#1-obtain-api-key)
   - [2. Running Natively with Python (FastAPI + Uvicorn)](#2-running-natively-with-python-fastapi--uvicorn)
   - [3. Running with Docker Compose](#3-running-with-docker-compose)
   - [4. Testing API Endpoints (PowerShell & Bash)](#4-testing-api-endpoints-powershell--bash)

---

## Executive Summary

**LinkPlease Backend** is a production-grade asynchronous automation service built for Instagram comment monitoring and automated Direct Message (DM) dispatching. Designed specifically for high-throughput, fault-tolerant social commerce workflows, the backend guarantees **sub-50ms HTTP response times** on incoming webhooks while reliably handling rate limits, network failures, out-of-order webhook delivery, and high-concurrency duplicate requests.

### Key Capabilities

- **Sub-50ms Webhook Response**: Ingests comment webhooks asynchronously and offloads execution to Celery background workers.
- **HMAC-SHA256 Cryptographic Verification**: Verifies incoming request signatures using constant-time digest comparison.
- **Rule Matching**: Case-insensitive keyword discovery matching defined trigger rules to custom DM messages.
- **Sliding Window Rate Limiter**: Enforces external provider limits (10 req / 60s) using Redis sorted sets (`ZSET`), honoring `Retry-After` HTTP headers.
- **Exponential Backoff Retries**: Retries transient errors (HTTP 429, 500) over 5 attempts (`2s`, `4s`, `8s`, `16s`, `32s`) while dropping non-retryable client errors (HTTP 400).
- **Status Reconciliation Worker**: Periodically checks mock API status via `GET /v1/dm/{id}` after dispatch to verify delivery.
- **Multi-Layer Deduplication**: Enforces database unique constraints (`UNIQUE(rule_id, user_id)`) and event idempotency.
- **Real-time Analytics**: Live database-driven metrics dashboard (`GET /stats`).

---

## PseudoGram API Specifications & Requirements

The project integrates with the external **PseudoGram Mock API** (`https://pseudogram-api.onrender.com`).

### API Key Acquisition Flow

Every request to the PseudoGram API requires an API key passed in the header `X-API-Key`. Obtaining a key involves two steps:

1. **Apply (`POST /v1/apply`)**:
   ```json
   {
     "name": "Sanjana",
     "email": "sanjana_kondragunta@srmap.edu.in",
     "phone": "+91 9849947774",
     "whatsapp": "+91 9849947774",
     "linkedin_url": "https://www.linkedin.com/in/sanjana-kondragunta-59493a290/"
   }
   ```

2. **Generate Key (`POST /v1/keygen`)**:
   ```json
   { "email": "sanjana_kondragunta@srmap.edu.in" }
   ```
   *Response*: `200 OK` `{"api_key": "c2FuamFuYV9rb25kcmFndW50YUBzcm1hcC5lZHUuaW4.2aa94619d65e96aa8603", "email": "..."}`

*(Automated using `python scripts/get_api_key.py`)*.

---

### Webhook Specifications & Cryptographic Security

The mock engine delivers events to `POST /webhook` with header `X-PseudoGram-Signature: sha256=<hex>` computed via HMAC-SHA256 using the API Key as the secret.

```json
{
  "event_id": "evt_01J8ZQ4K2N7RXA",
  "event_type": "comment.created",
  "sent_at": "2026-08-10T09:14:22.481Z",
  "data": {
    "comment_id": "cmt_9f2a7c",
    "post_id": "post_44de1b",
    "text": "PRICE please 🙏",
    "created_at": "2026-08-10T09:14:21.900Z",
    "from": {
      "user_id": "usr_3b91fe",
      "username": "arjun.shoots"
    }
  }
}
```

---

### Core Stream Guarantees & Edge Cases

1. **Repeated `event_id` (~8% Redelivery)**: The provider redelivers identical webhooks. Filtered at entry via PostgreSQL `events.event_id` unique checks (returns instant `200 OK` `duplicate_ignored`).
2. **Unordered Delivery**: Arrival order does not match `sent_at`. Handled asynchronously via Celery queue.
3. **`user_id` Identity**: DMs target recipient identity `from.user_id` (not username, as usernames change).
4. **`comment.deleted` Events**: Deletion webhooks contain only `comment_id`. Handled out-of-order via `deleted_comments` table to cancel pending DM tasks.

---

### Outbound DM Dispatch API Contract (`POST /v1/dm/send`)

- **Endpoint**: `POST https://pseudogram-api.onrender.com/v1/dm/send`
- **Headers**: `X-API-Key: <key>`, `Idempotency-Key: <rule_id>:<user_id>:<comment_id>`
- **Request Payload**:
  ```json
  {
    "recipient_user_id": "usr_3b91fe",
    "message": "Here's the price list: ...",
    "comment_id": "cmt_9f2a7c"
  }
  ```
- **Responses & Handling**:
  - **`202 Accepted`**: `{ "dm_id": "dm_7c1f0a", "status": "queued" }` (~15% eventually fail; checked out-of-band via reconciliation).
  - **`429 Rate Limited`**: `{"error": "rate_limited"}` (Exceeds 10 req / rolling 60s; `Retry-After` header gives backoff duration).
  - **`500 Server Error`**: `{"error": "internal_error"}` (~20% random transient failures; retryable with exponential backoff).
  - **`400 Bad Request`**: `{"error": "invalid_request"}` (Non-retryable client error; permanently sets status to `failed`).

---

### Status Reconciliation API Contract (`GET /v1/dm/{dm_id}`)

- **Endpoint**: `GET https://pseudogram-api.onrender.com/v1/dm/{dm_id}`
- **Headers**: `X-API-Key: <key>` *(Reads do not count against rate limit)*.
- **Response**:
  ```json
  {
    "dm_id": "dm_7c1f0a",
    "status": "delivered",
    "recipient_user_id": "usr_3b91fe",
    "updated_at": "2026-08-10T09:14:31.002Z"
  }
  ```
- **Statuses**: `queued`, `delivered`, `failed`. Terminal statuses are `delivered` and `failed`.

---

### Simulation & Ground Truth Verification API

- **Start Simulation (`POST /v1/simulate/start`)**:
  ```json
  {
    "webhook_url": "https://your-app.example.com/webhook",
    "count": 500,
    "duration_seconds": 10
  }
  ```
- **Fetch Ground Truth (`GET /v1/simulate/{run_id}/truth`)**:
  Returns exact event dispatch logs and recipient matching metrics to compare against local `GET /stats`.

---

## System Architecture & Workflow

### High-Level System Architecture Diagram

```text
Incoming Webhook (POST /webhook)
          │
          ▼
┌──────────────────────────┐
│  FastAPI Webhook Server  │ ──► HMAC-SHA256 Signature Check (401 Unauthorized if invalid)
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

### End-to-End Execution Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant IG as PseudoGram / User
    participant API as FastAPI Webhook API
    participant DB as PostgreSQL DB
    participant Queue as Redis / Celery
    participant Worker as Celery Worker
    participant MockAPI as Mock PseudoGram API

    IG->>API: POST /webhook (X-PseudoGram-Signature, Payload)
    API->>API: Verify HMAC-SHA256 Signature
    alt Invalid Signature
        API-->>IG: HTTP 401 Unauthorized
    else Valid Signature
        API->>DB: Check if event_id exists
        alt Duplicate Event
            API->>DB: Insert into duplicate_logs
            API-->>IG: HTTP 200 OK (duplicate_ignored)
        else New Event
            API->>DB: Insert raw Event record (processed=False)
            API->>Queue: Enqueue process_webhook_event_task
            API-->>IG: HTTP 200 OK (accepted <50ms)
        end
    end

    Queue->>Worker: Consume process_webhook_event_task
    Worker->>DB: Fetch matching Rules for comment text
    loop For each matching Rule
        Worker->>DB: Attempt create DM record (rule_id, user_id)
        alt Unique Constraint Violation (Duplicate DM)
            Worker->>DB: Record duplicate_log (duplicate_dm)
        else Created New DM
            Worker->>Queue: Enqueue send_dm_task(dm_id)
        end
    end

    Queue->>Worker: Consume send_dm_task
    Worker->>Worker: Acquire Redis Sliding Window Rate Limit Slot
    alt Rate Limit Exceeded / 429
        Worker->>Queue: Re-queue with Retry-After / Wait Countdown
    else Slot Acquired
        Worker->>MockAPI: POST /v1/dm/send (Idempotency-Key)
        alt HTTP 202 Accepted
            Worker->>DB: Update DM status="queued", set dm_id
            Worker->>Queue: Schedule reconcile_dm_task (countdown=10s)
        else HTTP 429 / 500
            Worker->>Queue: Schedule Retry (Backoff: 2s, 4s, 8s, 16s, 32s)
        else HTTP 400
            Worker->>DB: Update DM status="failed"
        end
    end

    Queue->>Worker: Consume reconcile_dm_task (after 10s)
    Worker->>MockAPI: GET /v1/dm/{dm_id}
    Worker->>DB: Reconcile status ('delivered', 'failed', 'queued')
```

---

## Tech Stack & Infrastructure

| Layer | Technology | Function / Rationale |
| :--- | :--- | :--- |
| **Language** | Python 3.11+ | Clean syntax, robust async context managers, extensive ecosystem |
| **Web Framework** | FastAPI + Uvicorn | High-performance ASGI server with Pydantic validation |
| **Database** | PostgreSQL / SQLite | ACID-compliant state storage (`events`, `rules`, `dms`, `stats`) |
| **ORM & Migrations** | SQLAlchemy + Alembic | Schema versioning and type-safe transactional queries |
| **Cache & Task Broker** | Redis 7 | High-speed message broker & atomic sliding window rate limiter |
| **Task Queue** | Celery 5 | Distributed background task runner with retry backoffs and countdowns |
| **HTTP Client** | HTTPX | Modern async-native HTTP client for API dispatch and polling |
| **Testing** | Pytest + Pytest-Cov | Automated unit & integration suite with >90% coverage |
| **Containerization** | Docker & Docker Compose | Container orchestration for `api`, `worker`, `postgres`, `redis` |

---

## Data Model & Database Schema

### Database Tables Specification

1. **`rules`**: Stores keyword trigger rules.
   - `id` (`VARCHAR(64)` PK)
   - `keyword` (`VARCHAR(255)` Indexed)
   - `dm_message` (`TEXT`)
   - `created_at` (`TIMESTAMP`)

2. **`events`**: Audit log of incoming webhooks.
   - `event_id` (`VARCHAR(255)` PK)
   - `event_type` (`VARCHAR(100)`)
   - `comment_id` (`VARCHAR(255)`)
   - `processed` (`BOOLEAN`)
   - `created_at` (`TIMESTAMP`)

3. **`dms`**: Core transactional record for direct messages.
   - `id` (`VARCHAR(64)` PK)
   - `rule_id` (`VARCHAR(64)` FK `rules.id`)
   - `user_id` (`VARCHAR(255)`)
   - `comment_id` (`VARCHAR(255)`)
   - `dm_id` (`VARCHAR(255)` Nullable)
   - `status` (`VARCHAR(50)`: `queued`, `delivered`, `failed`)
   - `retry_count` (`INTEGER`)
   - `created_at` / `updated_at` (`TIMESTAMP`)
   - **Constraint**: Composite Unique Key `UNIQUE(rule_id, user_id)`

4. **`deleted_comments`**: Out-of-order deletion tracker.
   - `comment_id` (`VARCHAR(255)` PK)
   - `created_at` (`TIMESTAMP`)

5. **`duplicate_logs`**: Operational metric log for deduplication.
   - `id` (`INTEGER` PK Auto-increment)
   - `duplicate_type` (`VARCHAR(50)`: `duplicate_event` or `duplicate_dm`)
   - `reference_id` (`VARCHAR(255)`)
   - `created_at` (`TIMESTAMP`)

---

## Core Services & Technical Implementation

### 1. Sub-50ms Webhook Ingestion & HMAC Verification
- `POST /webhook` verifies request body using HMAC-SHA256 (`X-PseudoGram-Signature`).
- Saves raw event payload directly to DB `events` table and hands processing off to Celery background threads to guarantee response times below 50ms.

### 2. Case-Insensitive Keyword Matching Engine
- Function `find_matching_rules(comment_text, db)` inspects comments against active rules, matching keywords case-insensitively.

### 3. Redis Sliding-Window Rate Limiter
- Uses Redis sorted sets (`ZSET`) under key `dm_rate_limiter`.
- Enforces max 10 calls per rolling 60s. On HTTP 429 response, reads `Retry-After` header and dynamically injects wait delays into the limiter set.

### 4. Exponential Backoff Retry System
- Retries transient errors (HTTP 429 and 500) over 5 attempts (`2s`, `4s`, `8s`, `16s`, `32s`).
- Permanent client errors (HTTP 400) bypass retries and immediately set status to `failed`.

### 5. Status Reconciliation Worker
- After HTTP 202 Accepted response, schedules `reconcile_dm_task` after 10 seconds.
- Queries `GET /v1/dm/{dm_id}` to update DB status to `delivered` or trigger re-sending if provider status is `failed`.

### 6. Multi-Layer Deduplication Engine
- **Layer 1**: Primary key uniqueness on `events.event_id` prevents duplicate webhook processing.
- **Layer 2**: Database unique constraint `UNIQUE(rule_id, user_id)` on `dms` prevents sending multiple DMs to the same recipient for the same rule.

### 7. Out-of-Order & Deleted Comment Event Handling
- `comment.deleted` events store `comment_id` in `deleted_comments` table and mark pending DMs as `failed`.
- `send_dm_task` verifies if a comment was marked deleted before attempting outbound HTTP dispatch.

---

## Failure Mode Analysis & Engineering Limitations

1. **Process Restarts During Task Countdown**: Uncommitted worker retries held in volatile memory are recovered via PostgreSQL DB queries checking stagnant `queued` records older than 5 minutes.
2. **Microsecond Duplicate Race Conditions**: Concurrent parallel worker threads hit `UNIQUE(rule_id, user_id)` constraint in PostgreSQL, safely catching `IntegrityError` and registering duplicate metrics.
3. **Redis Broker Volatile Queue Loss**: Saved DB `events` records with `processed=False` allow zero-data-loss queue re-population upon Redis recovery.
4. **PostgreSQL Connection Pool Exhaustion**: Connection pool multiplexing via **PgBouncer** protects database connection pools under burst spikes >500 req/sec.

---

## Testing & Quality Assurance

### Pytest Test Suite Execution (33 Passed, 84% Coverage)

```text
======================= 33 passed, 5 warnings in 8.53s ========================
```

#### Coverage Matrix:
- `app/api/rules.py`: **100%**
- `app/api/stats.py`: **100%**
- `app/api/webhook.py`: **85%**
- `app/models/*`: **100%**
- `app/services/signature_service.py`: **100%**
- `app/services/retry_service.py`: **93%**
- `app/utils/rate_limiter.py`: **91%**
- **Total Project Coverage**: **84%**

---

### Module-by-Module Test Breakdown

```powershell
# Run complete test suite
python -m pytest --cov=app --cov-report=term-missing

# Test specific modules
python -m pytest tests/test_webhook.py -v
python -m pytest tests/test_rate_limiter.py -v
python -m pytest tests/test_celery_worker.py -v
python -m pytest tests/test_reconciliation.py -v
```

---

### Load Testing & Simulation Tool

```bash
python scripts/load_test.py --api-key c2FuamFuYV9rb25kcmFndW50YUBzcm1hcC5lZHUuaW4.2aa94619d65e96aa8603 --webhook-url YOUR_PUBLIC_WEBHOOK_URL
```

---

## Deployment & Quickstart Guide

### 1. Obtain API Key
```bash
python scripts/get_api_key.py --name "Sanjana" --email "sanjana_kondragunta@srmap.edu.in" --phone "+91 9849947774" --linkedin "https://www.linkedin.com/in/sanjana-kondragunta-59493a290/"
```

### 2. Running Natively with Python (FastAPI + Uvicorn)
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 3. Running with Docker Compose
```bash
docker-compose up --build -d
```

### 4. Testing API Endpoints (PowerShell & Bash)

* **Check System Health**:
  ```powershell
  Invoke-RestMethod -Uri "http://localhost:8000/health"
  ```
* **Create Rule**:
  ```powershell
  Invoke-RestMethod -Uri "http://localhost:8000/rules" -Method Post -ContentType "application/json" -Body '{"keyword":"PRICE","dm_message":"Here is our price list: https://example.com"}'
  ```
* **Fetch Live Stats**:
  ```powershell
  Invoke-RestMethod -Uri "http://localhost:8000/stats"
  ```

