# Decisions

## ADR 001: User identity comes from registered accounts

**Decision:** `/auth/register` and `/auth/login` authenticate a username/password pair. Passwords are bcrypt hashes, and JWT subjects are UUIDs of persisted user records. The old `/auth/token` path remains as a deprecated alias to login and requires credentials.

**Tradeoff:** Access tokens expire after 30 minutes. There is no refresh token because safe rotation and revocation need a persisted token lifecycle; clients sign in again when the access token expires.

## ADR 002: Endpoint throttling is process-local

**Decision:** Auth and upload routes use configurable fixed-window limits in the API process.

**Tradeoff:** This needs no new infrastructure and protects a single API instance. Limits are per process, so a horizontally scaled deployment should replace the in-memory limiter with a shared Redis limiter.

## ADR 003: Uploads require a recognizable CSV contract

**Decision:** Uploads must use a `.csv` filename, an accepted CSV media type, and include `date`, `merchant`, `amount`, and `currency` headers. `txn_id` and `account_id` remain optional.

**Tradeoff:** The early check rejects malformed inputs before queueing work, while allowing statements without a transaction reference or account identifier.

## ADR 004: Duplicate rows require a complete reference-backed match

**Decision:** Drop a row only when account ID, parsed date, amount, currency, normalized merchant, and a present transaction/reference ID all match. Without a reference, keep repeated core signatures and mark later occurrences `possible_duplicate`. Report dropped and flagged counts in the job summary.

**Tradeoff:** This preserves legitimate repeated charges when a source omits transaction references. Unreferenced repetitions require review instead of automatic removal.

## ADR 005: Currency-aware MAD replaces the 3× median threshold

**Decision:** The statistical rule uses a median and modified z-scores derived from MAD within `(account_id, currency)` groups. It requires five observations, a score above 3.5, and an absolute amount deviation of at least 1,000 by default. MAD-zero groups are skipped. Domestic merchant names live in JSON configuration.

**Tradeoff:** Unlike a 3× median cutoff, MAD measures each value's robust distance from the group's median and is less sensitive to skew and extreme values. Small or uniform groups produce no statistical alert, reducing unstable scores at the cost of missing outliers in sparse groups. The deterministic merchant/currency rule still applies.

## ADR 006: Celery redelivery replaces job results atomically

**Decision:** Workers acknowledge after completion, reject work lost with the worker, apply bounded exponential backoff with jitter to retryable LLM failures, and replace transaction/summary rows in the final transaction. A completed job is a no-op on redelivery.

**Tradeoff:** Provider calls can repeat after transient failures. The final result remains idempotent for a job ID.

## ADR 007: Operational metrics use persisted job measurements

**Decision:** `/metrics` derives job status counts, durations, anomaly totals, and LLM latency/failure samples from PostgreSQL. Request and job IDs are included in JSON log records, and `/ready` checks PostgreSQL and Redis.

**Tradeoff:** Scrapes stay consistent across API replicas and survive process restarts, while each scrape reads persisted job measurements and its database cost grows with job history.

## ADR 008: Celery and Redis separate request latency from batch work

**Decision:** FastAPI stores the upload and enqueues a job ID in Redis; Celery workers perform file processing independently.

**Tradeoff:** The broker and worker add operational services, but uploads do not wait for categorization and large files do not block API workers.

## ADR 009: Final job results commit as one database transaction

**Decision:** Transactions, the summary, and `completed` status are committed together after all processing succeeds. Existing rows for the same job ID are replaced in that transaction on a retry.

**Tradeoff:** The worker holds the final result set until persistence, using memory proportional to the processed rows. Readers see either the prior result or the new complete result, not a partial set.

## ADR 010: The mock LLM is a supported zero-key mode

**Decision:** Missing credentials select a deterministic local response path. Provider responses use Pydantic schemas and malformed category output becomes `Uncategorized`.

**Tradeoff:** The mock makes development, CI, and demos reproducible without provider costs. It does not demonstrate the quality or latency of a live model.

## ADR 011: Pagination and category totals are database queries

**Decision:** Result pages use SQL `OFFSET`/`LIMIT`; category totals and counts use grouped SQL aggregates.

**Tradeoff:** PostgreSQL performs filtering and aggregation without loading every result into API memory. Very deep offset pages can still become expensive; cursor pagination is a future option.

## ADR 012: Tenant isolation is enforced at job access

**Decision:** The JWT subject is the persisted user UUID. Job queries and mutations compare that identity with `jobs.owner_id` and return not found for inaccessible jobs.

**Tradeoff:** This keeps ownership checks centralized in the API and avoids exposing whether another tenant's job exists. The worker operates on trusted internal job IDs after enqueue.
