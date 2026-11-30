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
