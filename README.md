# Raijin

**An asynchronous financial CSV pipeline that validates, deduplicates, flags anomalies, and summarizes transactions with per-user access control.**

[![CI](https://github.com/Spidey173/Raijin/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/Raijin/actions/workflows/ci.yml)
[![App Coverage](https://img.shields.io/badge/app%20coverage-88.38%25-brightgreen)](#quality-and-measurements)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Celery](https://img.shields.io/badge/Celery-5.4%2B-37814A.svg?logo=celery)](https://docs.celeryq.dev)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791.svg?logo=postgresql)](https://www.postgresql.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## Highlights

- **Async pipeline:** FastAPI accepts a CSV and returns a job ID; Celery and Redis handle background processing.
- **Careful data quality:** Reference-backed duplicates are dropped, unreferenced repeats are kept and flagged, and anomaly rules use currency-aware MAD scoring.
- **Tenant-aware security:** Passwords are bcrypt-hashed, JWT subjects come from stored users, and job access checks enforce ownership.
- **Safe AI path:** Provider output is schema-validated, account IDs are redacted by default, and the mock fallback runs with zero API keys.
- **Operational visibility:** JSON logs correlate `request_id` and `job_id`; `/health`, `/ready`, `/metrics`, and optional Flower are included.
- **Measured quality:** 73 collected tests, **88.38% app coverage** on PostgreSQL, and a measured 50k-row benchmark.

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

The API and Swagger UI are available at [http://localhost:8000](http://localhost:8000) and [http://localhost:8000/docs](http://localhost:8000/docs). No provider key is required; the mock LLM fallback keeps the complete flow runnable. If a default host port is already occupied, change `API_PUBLISHED_PORT`, `POSTGRES_PUBLISHED_PORT`, or `REDIS_PUBLISHED_PORT` in `.env`.

For deployment, set `APP_ENV=production` and replace `SECRET_KEY` with a unique random value of at least 32 characters. Startup rejects the development default and short secrets outside development.

The Groq default in `.env.example`, `qwen/qwen3.8-27b`, is listed in the [current Groq supported-model catalog](https://console.groq.com/docs/models).

Common local commands are available through `make up`, `make test`, `make lint`, `make migrate` (against the running Compose API container), and `make bench`. An authenticated end-to-end shell example is in [`examples/api-flow.sh`](examples/api-flow.sh); set `RAIJIN_EXAMPLE_USERNAME` and `RAIJIN_EXAMPLE_PASSWORD` before running it.

Register, upload the included [sample CSV](transactions.csv), and poll the returned job ID:

```bash
curl -X POST http://localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo-user","password":"local-demo-password"}'

TOKEN='<access_token from the response>'
curl -X POST http://localhost:8000/jobs/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F 'file=@transactions.csv;type=text/csv'

JOB_ID='<job_id from the upload response>'
curl "http://localhost:8000/jobs/$JOB_ID/status" \
  -H "Authorization: Bearer $TOKEN"
curl "http://localhost:8000/jobs/$JOB_ID/results?page=1&size=20" \
  -H "Authorization: Bearer $TOKEN"
```

For the optional worker dashboard, run `docker compose --profile monitoring up --build -d flower`; it is served at [http://localhost:5555](http://localhost:5555).

## Architecture

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant API as FastAPI
    participant PG as PostgreSQL
    participant Files as Shared upload volume
    participant Redis
    participant Worker as Celery worker
    participant LLM as Provider or mock

    Client->>API: Register or log in
    API->>PG: Verify user / store bcrypt hash
    API-->>Client: HS256 access token
    Client->>API: Upload validated CSV
    API->>PG: Create owned pending job
    API->>Files: Write CSV
    API->>Redis: Enqueue job_id
    API-->>Client: 201 Created + job_id
    Redis->>Worker: Deliver task
    Worker->>Files: Read CSV
    Worker->>Worker: Clean, deduplicate, detect anomalies, aggregate
    Worker->>LLM: Send permitted prompt fields
    LLM-->>Worker: Validated response or mock result
    Worker->>PG: Atomic transaction + summary + completed state
    Client->>API: Poll status / fetch result page
    API->>PG: Check ownership and query page/aggregates
    API-->>Client: Status, summary, or results
```

The API and worker mount the same `uploads_shared` volume. PostgreSQL stores users, jobs, results, and the measurements scraped by `/metrics`; Redis carries Celery messages. For component details and data boundaries, see [Architecture](docs/ARCHITECTURE.md) and [LLM data handling](docs/LLM_DATA.md).

## API workflow

| Endpoint | Purpose |
| --- | --- |
| `POST /auth/register` | Create an account and return an access token |
| `POST /auth/login` | Verify credentials and return an access token |
| `POST /jobs/upload` | Validate and queue one CSV statement |
| `GET /jobs/{job_id}/status` | Read progress and summary for an owned job |
| `GET /jobs/{job_id}/results?page=1&size=20` | Read a database-paginated result page |
| `POST /jobs/{job_id}/retry` | Requeue an owned failed job |
| `GET /health`, `GET /ready` | Liveness and PostgreSQL/Redis readiness |
| `GET /metrics` | Prometheus text metrics |

Uploads require a `.csv` filename, an accepted CSV content type, and `date`, `merchant`, `amount`, and `currency` columns. `txn_id` and `account_id` are optional. `POST /auth/token` remains a deprecated alias for login and requires credentials. Access tokens expire after 30 minutes by default; clients sign in again because refresh-token rotation and revocation are not implemented.

## Design Decisions and Tradeoffs

- **Celery and Redis:** Heavy parsing and model calls run outside API workers, which keeps uploads responsive. The tradeoff is operating a broker and worker alongside the API.
- **Atomic result persistence:** Transaction rows, the summary, and completed status commit together; redelivery replaces results for the same job. This avoids partial result sets but holds the result batch in worker memory until commit.
- **Per-account, per-currency statistics:** INR and USD amounts are scored in separate `(account_id, currency)` groups so one currency does not distort another's baseline.
- **MAD instead of a 3× median cutoff:** Modified z-scores use median absolute deviation and are less sensitive to skew and extreme values. Groups need at least five rows; zero-MAD groups are skipped. A configured absolute deviation floor reduces noise.
- **Mock LLM fallback:** A deterministic fallback lets local development, tests, and demos run without credentials or provider spend. It is not a measure of live-provider quality.
- **Database-level pagination:** PostgreSQL applies `LIMIT`/`OFFSET` and grouped aggregates, keeping API memory bounded. Very deep offset pages can still become slower.
- **Tenant isolation:** JWT subjects are stored user UUIDs; job routes compare that identity with `jobs.owner_id` and hide another tenant's job with a not-found response.

The short ADRs live in [docs/DECISIONS.md](docs/DECISIONS.md).

## Limitations and Roadmap

- One job processes one CSV; there is no multi-file merge or cross-file reconciliation.
- Anomaly detection is deterministic and rule-based; there is no trained ML anomaly model.
- Database files, uploaded CSVs, and persisted transaction data are not encrypted at rest by the application.
- Auth and upload rate limits are in-memory per API process. They do not aggregate across multiple API workers; a scaled deployment should use a shared Redis limiter.
- There is no refresh-token lifecycle or token revocation store.
- `/metrics` reconstructs measurements from PostgreSQL on each scrape, so scrape cost grows with job history.

## Demo capture placeholder

> **Demo placeholder:** Embed `docs/assets/raijin-demo.gif` or add Swagger UI and sample-output screenshots here after capture.

Capture a 20–30 second GIF or two screenshots that show:

1. Swagger UI at `/docs` with registration/login and the bearer-token authorization control. Hide the token and password.
2. Uploading `transactions.csv` and receiving HTTP 201 with a job ID.
3. The status changing to `completed`, with 95 raw rows, 85 clean rows, 10 dropped duplicates, and 10 anomalies.
4. A paginated result page, an anomaly entry with its rule/reason, and `/metrics` with job and anomaly series.

Keep `.env`, credentials, JWTs, and provider keys out of the capture.

## Quality and Measurements

- `pytest -v`: **73 tests collected**. CI runs the suite on Python 3.11 and 3.12 against a PostgreSQL 16 service and fails below 85% app coverage.
- Latest local PostgreSQL-backed run: **73 passed, 88.38% app coverage**. Ruff, mypy on typed app modules, and pre-commit hooks passed.
- The benchmark utility is [`scripts/benchmark.py`](scripts/benchmark.py). On 2026-12-01, it processed **50,000 rows (3,333,398 CSV bytes) in 31.386 seconds** on the local ARM64 Docker Compose/OrbStack stack with PostgreSQL 16, Redis 7, and mock LLM. Timing starts at upload submission and ends when the job status is completed; it excludes CSV generation and login. This is one local measurement, not a hardware-independent guarantee.

## License

Raijin is distributed under the [MIT License](LICENSE).

## Project Tree

```text
Raijin/
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── __init__.py
│   ├── auth.py
│   ├── celery_app.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── observability.py
│   ├── rate_limit.py
│   ├── tasks.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── job.py
│   │   ├── summary.py
│   │   ├── transaction.py
│   │   └── user.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   └── jobs.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── job.py
│   │   ├── summary.py
│   │   └── transaction.py
│   └── services/
│       ├── __init__.py
│       ├── anomaly.py
│       ├── cleaning.py
│       ├── domestic_usd_merchants.json
│       └── llm.py
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DECISIONS.md
│   ├── FAQ.md
│   └── LLM_DATA.md
├── examples/
│   └── api-flow.sh
├── migrations/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 001_initial.py
│       ├── 002_add_job_progress.py
│       ├── 003_add_job_owner_id.py
│       ├── 004_add_users.py
│       ├── 005_pipeline_quality_metadata.py
│       └── 006_add_operational_metrics.py
├── scripts/
│   ├── __init__.py
│   └── benchmark.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_anomaly.py
│   ├── test_api.py
│   ├── test_auth.py
│   ├── test_benchmark.py
│   ├── test_cleaning.py
│   ├── test_llm.py
│   └── test_task_retries.py
├── .env.example
├── .gitignore
├── .pre-commit-config.yaml
├── CONTRIBUTING.md
├── Dockerfile
├── LICENSE
├── Makefile
├── README.md
├── alembic.ini
├── docker-compose.yml
├── pyproject.toml
├── requirements-dev.txt
├── requirements.txt
└── transactions.csv
```

The tree matches the checked-in paths returned by `rg --files --hidden` (excluding Git metadata and ignored caches). See [CONTRIBUTING.md](CONTRIBUTING.md) for local quality checks and [FAQ](docs/FAQ.md) for beginner explanations.
