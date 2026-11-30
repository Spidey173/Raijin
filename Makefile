.PHONY: up test lint migrate bench

up:
	docker compose up --build

test:
	pytest -v --cov=app --cov-report=term-missing --cov-fail-under=85

lint:
	ruff check .
	mypy

migrate:
	docker compose exec api alembic upgrade head

bench:
	python scripts/benchmark.py
