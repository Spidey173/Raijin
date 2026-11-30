# Contributing

## Set up a local environment

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

For the full service stack, run `docker compose up --build`. The default local test fixture uses SQLite. To exercise tests against PostgreSQL, set `TEST_DATABASE_URL` to a disposable test database before running pytest; the fixture creates and drops its tables for each test.

## Run the quality gates

```bash
ruff check .
mypy
pre-commit run --all-files
pytest -v --cov=app --cov-report=term-missing --cov-fail-under=85
```

CI runs tests on Python 3.11 and 3.12 against a PostgreSQL 16 service, exercises Alembic upgrade/downgrade/upgrade against PostgreSQL, and builds the Docker image. Do not point `TEST_DATABASE_URL` at a database containing data you want to keep.

## Schema and API changes

- Add an Alembic migration for schema changes and verify both upgrade and downgrade.
- Preserve existing API contracts or update tests and documentation when they change.
- Keep tenant ownership checks on every job read or mutation.
- Keep the mock LLM path functional so local development and tests need no provider key.
- Do not add runtime dependencies for tooling; add development-only tools to `requirements-dev.txt` with a clear reason.

## Benchmarking

With the API and worker running, set `RAIJIN_BENCHMARK_USERNAME` and `RAIJIN_BENCHMARK_PASSWORD`, then run `python scripts/benchmark.py`. The script registers the user if needed, generates 50,000 CSV rows by default, uploads them, and reports elapsed time through job completion.

## Commits

Use conventional commit prefixes such as `feat:`, `fix:`, `docs:`, `test:`, and `chore:`. Keep a change focused and include its tests and documentation in the same change.
