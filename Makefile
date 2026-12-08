# ABPM — zadania developerskie (Linux/macOS/Git Bash). Windows bez make: npm run setup|dev|test|lint.
PY := backend/.venv/bin/python
ifeq ($(OS),Windows_NT)
PY := backend/.venv/Scripts/python
endif

.PHONY: setup lint test test-backend test-frontend dev migrate up down

setup:
	node scripts/setup.mjs

lint:
	cd backend && $(abspath $(PY)) -m ruff check . && $(abspath $(PY)) -m ruff format --check . && $(abspath $(PY)) -m mypy app modules
	cd frontend && npm run lint && npm run typecheck

test: test-backend test-frontend

test-backend:
	cd backend && $(abspath $(PY)) -m pytest

test-frontend:
	cd frontend && npm test

dev:
	node scripts/dev.mjs

migrate:
	cd backend && $(abspath $(PY)) -m alembic upgrade head

up:
	docker compose -f infra/docker-compose.yml --env-file .env up -d --build

down:
	docker compose -f infra/docker-compose.yml --env-file .env down
