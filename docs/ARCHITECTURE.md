# Architecture

Raijin accepts a CSV through FastAPI, records an owned job in PostgreSQL, and sends its UUID to Celery through Redis. The API and worker share a Docker volume for uploaded files. The worker cleans rows, applies duplicate and anomaly rules, categorizes only uncategorized rows, calculates totals, and commits final transactions and the summary together.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as FastAPI
    participant PG as PostgreSQL
    participant Files as Shared upload volume
    participant Redis
    participant Worker as Celery worker
    participant LLM as Configured LLM or mock

    Client->>API: Register or log in
    API->>PG: Store user and bcrypt hash / verify password
    API-->>Client: Short-lived HS256 access token
    Client->>API: Upload CSV with bearer token
    API->>PG: Create pending job with owner and request ID
    API->>Files: Write validated CSV
    API->>Redis: Enqueue process_csv_job(job_id)
    API-->>Client: 201 Created with job_id
    Redis->>Worker: Deliver job
    Worker->>Files: Read CSV from shared volume
    Worker->>Worker: Clean, deduplicate, detect anomalies, aggregate
    Worker->>LLM: Send safe category fields / summary aggregates
    LLM-->>Worker: Structured response or mock response
    Worker->>PG: Atomically replace transactions, summary, and completed status
    Client->>API: Poll status or request paginated results
    API->>PG: Enforce job ownership and query page/aggregates
    API-->>Client: Status, summary, or result page
```

## Runtime components

- **API:** Authenticates users, validates CSV extension/media type/required headers, enforces size and rate limits, writes the upload, and enqueues work. `/health` is liveness; `/ready` checks PostgreSQL and Redis.
- **Celery and Redis:** Redis is the broker and result backend. The worker acknowledges after processing, retries transient LLM failures with bounded exponential backoff and jitter, and has soft/hard time limits.
- **PostgreSQL:** Stores users, jobs, transactions, summaries, and persisted operational measurements. Alembic owns schema changes. The final transaction rows, summary, and completed state commit atomically.
- **Shared volume:** API and worker mount `uploads_shared` at `/app/uploads`. A one-shot Compose initializer fixes directory ownership before the API and non-root worker start.
- **LLM adapter:** Supports Groq, Gemini, Anthropic, and OpenAI. Provider responses are validated; malformed categories become `Uncategorized`. With no usable key, the deterministic mock keeps the full pipeline runnable.

## Tenant and data boundaries

The access-token subject is the UUID from the registered `users` row. Job reads and mutations compare the authenticated user ID with `jobs.owner_id`; a user cannot fetch another tenant's job. The worker receives only a job UUID and reads its source file locally. See [LLM data handling](LLM_DATA.md) for the provider fields and account-ID redaction behavior.

## Observability

JSON logs carry `job_id` and `request_id` fields. Uploads preserve the request ID on the job so worker logs can continue the same trace. `/metrics` exposes PostgreSQL-derived job counts, processing durations, anomaly totals, and LLM latency/failure measurements. Flower is available with the Compose `monitoring` profile.
