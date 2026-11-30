# FAQ and key concepts

## What problem does Raijin solve?

Bank and card exports vary in date formats, merchant spellings, amount formatting, and category quality. Raijin validates and normalizes a statement, preserves legitimate repeat charges without references, flags suspicious patterns, categorizes missing labels, and calculates spend summaries. Upload requests return a job ID while the worker handles the heavier processing asynchronously.

## Key concepts

| Component | Role in Raijin |
| --- | --- |
| FastAPI | Authenticated upload, status, result, health, and metrics endpoints |
| Celery | Executes each CSV job outside the request process |
| Redis | Delivers Celery messages and stores task results |
| PostgreSQL | Persists users, jobs, transactions, summaries, and metrics inputs |
| Alembic | Applies reversible, versioned database migrations |
| MAD anomaly rule | Scores transaction amounts within account/currency groups using a robust median-based method |
| LLM adapter | Classifies missing categories and creates a narrative; uses a mock when keys are unavailable |

## Do I need a provider API key?

No. With no usable provider key, Raijin runs its mock LLM fallback. This keeps registration, upload, anomaly detection, persistence, and summary flow available without external credentials.

## Does a failed job leave partial transactions?

The task records progress separately, but final transaction rows, the job summary, and completed status are persisted in one database transaction. Retryable provider errors are retried; final result persistence is idempotent for a job ID.

## Can I upload multiple statements as one job?

No. Each job processes one CSV. Multi-file merge, cross-file account reconciliation, and automatic currency conversion are not implemented.
