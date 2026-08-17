# FAILURES.md — Known System Limitations & Failure Mode Analysis

This document details known failure modes, edge cases, and architectural limitations of the LinkPlease backend under production load and hostile network conditions.

---

### 1. Process Restarts During In-Memory Task Scheduling

* **Condition**: If a Celery worker container crashes or is abruptly terminated (e.g., OOM kill, deployment restart) while executing a retry countdown or waiting on an in-memory timer.
* **Impact**: Celery task retries scheduled via `countdown` or in-memory timers may be lost if Redis broker state was not persisted or if task execution was interrupted before state commit.
* **Analysis**: While DM records are saved in PostgreSQL with `status="queued"`, a hard worker crash during execution leaves the record in `queued` status without an active worker task. A periodic cleanup cron/sweeper is required to query stagnant `queued` records older than 5 minutes and re-enqueue them.

---

### 2. High-Concurrency Race Conditions on Rapid Duplicate Webhooks (< 20ms Window)

* **Condition**: Two identical webhook events containing the same `event_id` or matching the same `(rule_id, user_id)` arrive concurrently within a 10–20ms window across separate parallel worker threads.
* **Impact**: Both worker threads execute read queries (`db.query(DM).filter(rule_id, user_id).first()`) simultaneously. Because neither transaction has committed yet, both read queries return `None`. Both threads proceed to send HTTP requests to `POST /v1/dm/send`.
* **Analysis**: Although the database-level `UNIQUE(rule_id, user_id)` constraint prevents dual database records upon `db.commit()`, the outgoing HTTP call to the mock Instagram API was already dispatched by both threads. Using distributed Redis locks (`redlock` on `rule_id:user_id`) during DM processing prevents this race condition.

---

### 3. Redis Broker Failure & Volatile Queue Loss

* **Condition**: The Redis broker experiences an Out-Of-Memory (OOM) event, network partition, or ungraceful failure without persistent disk storage (`appendonly yes`).
* **Impact**: Webhook task messages that were enqueued in Redis memory but not yet processed by Celery workers are lost.
* **Analysis**: Because all incoming webhook payloads are saved synchronously into PostgreSQL (`events` table) in under 50ms before enqueuing, no raw event data is lost permanently. A recovery script can re-fetch `processed=False` events from PostgreSQL and re-submit them to Celery once Redis recovers.

---

### 4. PostgreSQL Database Connection Pool Exhaustion Under Heavy Burst Traffic

* **Condition**: An unexpected burst of 500+ webhooks per second hits the `/webhook` endpoint, exceeding the SQLAlchemy connection pool configuration (`pool_size=10, max_overflow=20`).
* **Impact**: Incoming HTTP requests wait for free database connection slots, leading to latency degradation or HTTP 500 internal server errors if connection checkout times out (>30s).
* **Analysis**: Although `/webhook` handles database interactions as lightweight inserts (<5ms), extreme spikes demand connection poolers like **PgBouncer** in production to multiplex thousands of transient connections into a smaller, fixed pool of PostgreSQL server connections.
