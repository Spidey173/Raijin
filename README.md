# ⚡ Raijin: AI-Powered Financial Transaction Processing Engine

[![CI](https://github.com/Spidey173/Raijin/actions/workflows/ci.yml/badge.svg)](https://github.com/Spidey173/Raijin/actions/workflows/ci.yml)
[![App Coverage](https://img.shields.io/badge/app%20coverage-88.38%25-brightgreen)](#running-automated-tests)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Celery](https://img.shields.io/badge/Celery-5.4+-37814A.svg?logo=celery&logoColor=white)](https://docs.celeryq.dev)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791.svg?logo=postgresql&logoColor=white)](https://www.postgresql.org)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D.svg?logo=redis&logoColor=white)](https://redis.io)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)

**Raijin** is a production-grade, asynchronous backend system that processes bank and credit card CSV statements. It ingests transaction files, cleans and deduplicates messy financial data, detects suspicious fraudulent anomalies, uses AI models to automatically categorize unlabeled expenses, and calculates executive spend analytics—all without blocking user requests.

---

## 🌟 What Problem Does Raijin Solve? (For Beginners)

When you download bank or credit card statements, you often face real-world data problems:
1. **Messy & Duplicate Rows:** Different date formats (`04-09-2024` vs `2024/02/05`), currency symbols (`$`, `₹`), comma-formatted amounts (`10,882.55`), and accidental duplicate charges.
2. **Missing Categories:** Statements often leave merchants uncategorized (e.g. `Swiggy` or `Uber` has no category).
3. **Suspicious Activity & Fraud:** Unusually large spikes (e.g. spending ₹1.9 lakh on a train ticket) or domestic Indian services billing in foreign currencies (USD).
4. **Performance Freezes:** Uploading 50,000 transactions at once would crash or freeze a standard web server if processed synchronously.

**Raijin solves this completely:** It accepts the upload in milliseconds, hands the heavy processing to an asynchronous **Celery worker** queue, runs statistical anomaly checks, uses an LLM to categorize transactions, and persists the clean results into **PostgreSQL**.

---

## 🏛️ System Architecture

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Client (Browser / Postman / cURL)
    participant API as 🚀 FastAPI Server
    participant Redis as 📬 Redis Message Queue
    participant Worker as ⚙️ Celery Worker
    participant DB as 🐘 PostgreSQL Database
    participant LLM as 🤖 LLM (Groq / Gemini / Claude / OpenAI)

    User->>API: POST /jobs/upload (Uploads CSV file)
    Note over API: Streams in 64KB chunks (50MB max ceiling)
    API->>DB: Create Job (status: pending, progress: 0%)
    API->>Redis: Enqueue process_csv_job(job_id)
    API-->>User: Returns 201 Created with { job_id }

    Redis->>Worker: Dispatch task to background worker
    Worker->>DB: Update Job status: processing (progress: 10%)
    
    Note over Worker: Step 1: Clean dates, format amounts, deduplicate
    Worker->>DB: Update progress: 30%
    
    Note over Worker: Step 2: Multi-currency statistical anomaly detection
    Worker->>DB: Update progress: 50%

    Note over Worker: Step 3: Batch AI categorization for uncategorized rows
    Worker->>LLM: Send batch with safe ID mapping
    LLM-->>Worker: Return categorized labels
    Worker->>DB: Update progress: 75%

    Note over Worker: Step 4: Deterministic spend aggregation & AI narrative
    Worker->>LLM: Generate summary narrative
    LLM-->>Worker: Narrative text
    Worker->>DB: Update progress: 90%

    Note over Worker: Step 5: Single atomic database commit
    Worker->>DB: Bulk insert Transactions + JobSummary + status: completed (progress: 100%)

    User->>API: GET /jobs/{job_id}/status
    API-->>User: Returns 100% progress & summary preview

    User->>API: GET /jobs/{job_id}/results?page=1&size=20
    Note over API: Performs SQL OFFSET/LIMIT + GROUP BY aggregation
    API-->>User: Returns paginated transactions & anomalies
```

---

## 🧩 Key Concepts Explained Simply

| Concept | What It Does In Raijin |
| :--- | :--- |
| **FastAPI** | High-performance Python web framework that validates requests, handles file uploads, and serves the REST API. |
| **Celery** | Asynchronous task queue that processes CSV files in the background so your web server stays fast and responsive. |
| **Redis** | In-memory message broker that holds pending tasks until Celery workers pick them up. |
| **PostgreSQL** | Production relational database that stores jobs, cleaned transactions, and spend summaries. |
| **Alembic** | Version-controlled database migration tool that automatically creates and updates database tables. |
| **Multi-Provider LLM** | Connects to **Groq**, **Google Gemini**, **Anthropic Claude**, or **OpenAI** to categorize unlabeled expenses. If no API key is provided, an internal mock engine runs so everything works out of the box! |
| **Multi-Currency Medians** | Calculates median spend per account *and* per currency, preventing USD charges from skewing INR statistics. |
| **Tenant Ownership** | Binds jobs to user identities (`X-User-ID`), ensuring users can only view and manage their own financial data. |

---

## ⚡ Quickstart: Run in 3 Minutes with Docker

The easiest way to run Raijin is with **Docker Compose**, which starts the API, Worker, Database, and Redis automatically.

### Step 1: Clone the Repository
```bash
git clone https://github.com/Spidey173/Raijin.git
cd Raijin
```

### Step 2: Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

*(Optional)* If you have an LLM API key, add it to `.env`:
```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your_key_here
GROQ_MODEL=qwen/qwen3.8-27b
```
> **Tip for Freshers:** Don't have an API key? No problem! Leave it as default—Raijin includes an automated fallback mock generator, so the entire pipeline runs without any paid keys or external setup.

### Step 3: Launch Services
```bash
docker compose up --build
```
Once started, the API is live at **[http://localhost:8000](http://localhost:8000)**.
- **Interactive Swagger Documentation:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Documentation:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## 🛠️ Alternative: Run Locally (Without Docker)

For learning, development, or running unit tests on your machine:

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up environment
cp .env.example .env

# 4. Run tests
pytest -v

# 5. Start the API server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📖 Step-by-Step API Walkthrough

Here is how to authenticate and test the pipeline using `curl` or [Swagger UI](http://localhost:8000/docs).

### 1. Register and obtain a signed JWT token
Register a username and password. Raijin stores a bcrypt password hash and places the database user's UUID in the HS256 token subject:

```bash
curl -X POST "http://localhost:8000/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"username": "john_doe", "password": "a-long-password"}'
```
**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user_id": "e7ef048b-05dc-4ed7-ae03-cc64e7d7021b",
  "expires_in_seconds": 1800
}
```

Use `POST /auth/login` with the same credentials after registration. `POST /auth/token` remains as a deprecated, credential-required alias for compatibility; sending only a `user_id` no longer issues a token. Access tokens expire after 30 minutes by default. There is no refresh token: refresh rotation and revocation need a persisted token lifecycle, so clients must sign in again after expiry.

Every request verifies the token signature and expiry. Unauthenticated callers cannot spoof `X-User-ID` or impersonate another tenant. Configure `APP_ENV=production` and a unique random `SECRET_KEY` of at least 32 characters outside development.

---

### 2. Upload a CSV Statement
Save your token in a shell variable and upload a statement (Raijin includes a ready-to-test sample: [`transactions.csv`](file:///Users/spidey./Downloads/Spidey/Raijin/transactions.csv)):

```bash
TOKEN="<paste_access_token_here>"

curl -X POST "http://localhost:8000/jobs/upload" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@transactions.csv"
```
**Response:**
```json
{
  "job_id": "bc14f44e-71e3-4e09-9d6e-c833ef8e6be8"
}
```

---

### 3. Check Job Progress & Status
Track your job in real-time as it advances through progress stages (`10%` -> `30%` -> `50%` -> `75%` -> `90%` -> `100%`):

```bash
curl "http://localhost:8000/jobs/bc14f44e-71e3-4e09-9d6e-c833ef8e6be8/status" \
  -H "Authorization: Bearer $TOKEN"
```
**Response (When Completed):**
```json
{
  "job_id": "bc14f44e-71e3-4e09-9d6e-c833ef8e6be8",
  "owner_id": "john_doe",
  "status": "completed",
  "progress": "100%",
  "created_at": "2026-10-29T21:18:39.000000+00:00",
  "completed_at": "2026-10-29T21:18:39.105000+00:00",
  "row_count_raw": 95,
  "row_count_clean": 85,
  "dropped_duplicate_count": 10,
  "flagged_duplicate_count": 0,
  "error_message": null,
  "summary": {
    "row_count_raw": 95,
    "row_count_clean": 85,
    "dropped_duplicate_count": 10,
    "flagged_duplicate_count": 0,
    "total_spend_inr": 1156774.05,
    "total_spend_usd": 39846.98,
    "anomaly_count": 10,
    "dropped_duplicate_count": 10,
    "flagged_duplicate_count": 0,
    "risk_level": "medium"
  }
}
```

---

### 3. Retrieve Cleaned Results (Database-Level Pagination)
Results are paginated directly at the database engine so large datasets load instantaneously:

```bash
curl "http://localhost:8000/jobs/bc14f44e-71e3-4e09-9d6e-c833ef8e6be8/results?page=1&size=5" \
  -H "Authorization: Bearer $TOKEN"
```
**Response Preview:**
```json
{
  "job_id": "bc14f44e-71e3-4e09-9d6e-c833ef8e6be8",
  "status": "completed",
  "total_cleaned": 85,
  "total_anomalies": 10,
  "category_breakdown": {
    "Food": { "total_amount": 76540.20, "transaction_count": 12 },
    "Shopping": { "total_amount": 204555.77, "transaction_count": 19 },
    "Travel": { "total_amount": 424807.55, "transaction_count": 22 },
    "Utilities": { "total_amount": 248597.18, "transaction_count": 14 }
  },
  "summary": {
    "total_spend_inr": 1156774.05,
    "total_spend_usd": 39846.98,
    "anomaly_count": 10,
    "risk_level": "medium",
    "top_merchants": [
      { "merchant": "IRCTC", "spend": 424807.55, "currency": "INR" },
      { "merchant": "Jio Recharge", "spend": 248597.18, "currency": "INR" },
      { "merchant": "Flipkart", "spend": 204555.77, "currency": "INR" }
    ],
    "narrative": "Automated financial report: Transaction patterns reflect regular operational and personal expenses with expected distribution across domestic merchants."
  },
  "cleaned_transactions": [ ... ],
  "anomalies": [ ... ]
}
```

---

### 4. Retry a Failed Job
If a network blip or API timeout interrupted a job, you can retry it without re-uploading the file:

```bash
curl -X POST "http://localhost:8000/jobs/bc14f44e-71e3-4e09-9d6e-c833ef8e6be8/retry" \
  -H "Authorization: Bearer $TOKEN"
```

---

### 5. List All Jobs (With Tenant Isolation)
Users only see jobs they own:

```bash
curl "http://localhost:8000/jobs?status=completed&page=1&size=10" \
  -H "Authorization: Bearer $TOKEN"
```

---

## 🔍 Anomaly Detection Rules

Anomaly rules are registered behind a small `AnomalyRule` protocol. The default statistical rule uses the modified z-score based on median absolute deviation (MAD), grouped by `(account_id, currency)`. Groups need at least five observations; the score must exceed 3.5 and the deviation must exceed the configurable absolute-amount floor. Groups with MAD zero are skipped. A second rule reads domestic merchant names from `app/services/domestic_usd_merchants.json` and flags matching USD charges. Each flagged transaction retains the rule name, explanation, and score.

Deduplication drops only repeated rows that match account, date, amount, currency, normalized merchant, and a present transaction/reference ID. Rows without a reference are kept; later matching rows are marked `possible_duplicate`. The job summary reports dropped and flagged duplicate counts.

---

## 📂 Project Directory Structure

```text
Raijin/
├── .github/
│   └── workflows/
│       └── ci.yml               # Automated CI pipeline (Python 3.11 & 3.12)
├── app/
│   ├── auth.py                  # User/tenant identity resolution & ownership checks
│   ├── celery_app.py            # Celery worker initialization & configuration
│   ├── config.py                # Environment settings & directory validation
│   ├── database.py              # SQLAlchemy engine, connection pooling & SessionLocal
│   ├── main.py                  # FastAPI application entrypoint & CORS middleware
│   ├── tasks.py                 # Background Celery task with atomic persistence
│   ├── models/                  # SQLAlchemy ORM database models
│   │   ├── job.py               # Job table with progress & owner_id
│   │   ├── transaction.py       # Transactions table with anomaly columns & indexes
│   │   └── summary.py           # Job summaries table with JSON top merchants
│   ├── schemas/                 # Pydantic validation & response schemas
│   │   ├── job.py               # Job request & response models
│   │   ├── transaction.py       # Transaction serialization models
│   │   └── summary.py           # Summary response models
│   ├── services/                # Business logic engines
│   │   ├── cleaning.py          # CSV parsing, date normalization, deduplication
│   │   ├── anomaly.py           # Multi-currency statistical & domestic anomaly rules
│   │   └── llm.py               # Multi-provider AI classification & executive narrative
│   └── routers/
│       └── jobs.py              # REST API endpoints (upload, status, results, retry)
├── migrations/                  # Alembic database migration scripts
│   ├── versions/                # Versioned migration files (001, 002, 003)
│   └── env.py                   # Migration environment setup
├── tests/                       # Automated test suite (73 collected tests)
│   ├── conftest.py              # Pytest fixtures & in-memory SQLite setup
│   ├── test_api.py              # API endpoint, ownership, & end-to-end tests
│   ├── test_cleaning.py         # CSV parsing & deduplication tests
│   ├── test_anomaly.py          # Statistical & multi-currency anomaly tests
│   └── test_llm.py              # LLM prompt, retry, & provider selection tests
├── docker-compose.yml           # Multi-container orchestration (API, Worker, DB, Redis)
├── Dockerfile                   # Production Python 3.12 container specification
├── requirements.txt             # Pinned production Python dependencies
├── transactions.csv             # 95-row sample financial statement for testing
└── README.md                    # Project documentation
```

---

## 🧪 Running Automated Tests

Run the full automated test suite (includes unit, integration, and end-to-end pipeline execution):

```bash
pytest -v
```
Expected output:
```text
============================== 73 passed ==============================
```

## 📈 50k-Row Benchmark

The benchmark creates a synthetic CSV, authenticates, uploads it, and waits for the Celery job to complete. Set credentials for an existing benchmark user or a new username that can register:

```bash
export RAIJIN_URL=http://localhost:8000
export RAIJIN_BENCHMARK_USERNAME=benchmark-user
export RAIJIN_BENCHMARK_PASSWORD='use-a-local-test-password'
python scripts/benchmark.py
```

Measured on 2026-12-01 with Docker Compose on the local ARM64 OrbStack host, PostgreSQL 16, Redis 7, and the zero-key mock LLM fallback: **50,000 rows (3,333,398 CSV bytes) completed in 31.386 seconds**. The timer covers upload submission through the completed job response; CSV generation and login happen before timing. This is one local measurement, not a hardware-independent performance guarantee.

---

## ❓ Frequently Asked Questions (FAQ)

### 1. Do I need an OpenAI or Groq API key to run this?
**No.** Raijin includes a built-in mock response engine. If no API key is provided in `.env`, it automatically generates valid mock categories and financial narratives. You can run and test 100% of the project without entering any credentials.

### 2. Can I upload large CSV statements?
**Yes.** File uploads stream directly in 64 KB chunks up to a 50 MB ceiling, preventing memory spikes. Results are paginated with SQL `OFFSET` and `LIMIT` so multi-thousand transaction jobs query seamlessly.

### 3. What happens if a job fails halfway through?
Raijin uses **atomic database transactions**. If summary generation or network communication fails, the transaction is cleanly rolled back—no orphaned rows remain in the database. You can retry the job anytime via `POST /jobs/{id}/retry`.

---

## 📄 License
This project is open-source and available under the [MIT License](LICENSE).
