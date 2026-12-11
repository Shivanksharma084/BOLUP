# Bol UP — Development Makefile
# Usage: make <target>

.PHONY: help install dev test lint format typecheck migrate-up migrate-down clean docker-up docker-down docker-logs

# Default target
help:
	@echo "Bol UP — Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install        Install Python dependencies in venv"
	@echo "  make dev            Start development servers (backend + worker)"
	@echo ""
	@echo "Testing & Quality:"
	@echo "  make test           Run all tests"
	@echo "  make test-cov       Run tests with coverage report"
	@echo "  make lint           Run Ruff linter"
	@echo "  make format         Format code with Ruff"
	@echo "  make typecheck      Run MyPy type checking"
	@echo ""
	@echo "Database:"
	@echo "  make migrate-up     Apply database migrations"
	@echo "  make migrate-down   Rollback last migration"
	@echo "  make migrate-new    Create new migration (usage: make migrate-new MSG='description')"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-up      Start all services with Docker Compose"
	@echo "  make docker-down    Stop and remove all containers"
	@echo "  make docker-logs    View logs from all services"
	@echo "  make docker-restart Restart backend service"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean          Remove cache and build artifacts"
	@echo "  make bench          Run WER benchmark"
	@echo "  make shell          Open shell in backend container"

# Python virtual environment
VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
UVICORN := $(VENV)/bin/uvicorn
CELERY := $(VENV)/bin/celery
ALEMBIC := $(VENV)/bin/alembic
RUFF := $(VENV)/bin/ruff
MYPY := $(VENV)/bin/mypy
PYTEST := $(VENV)/bin/pytest

# Install dependencies
install: $(VENV)/bin/activate
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

$(VENV)/bin/activate:
	python -m venv $(VENV)

# Development servers
dev:
	$(UVICORN) app.main:app --host 0.0.0.0 --port 8000 --reload

worker:
	$(CELERY) -A app.services.celery_app worker --loglevel=info

# Testing
test:
	$(PYTEST)

test-cov:
	$(PYTEST) --cov=app --cov-report=html --cov-report=term-missing

test-async:
	$(PYTEST) -k "async" -v

# Linting & Formatting
lint:
	$(RUFF) check app/

format:
	$(RUFF) format app/

typecheck:
	$(MYPY) app/

# Database migrations
migrate-up:
	$(ALEMBIC) upgrade head

migrate-down:
	$(ALEMBIC) downgrade -1

migrate-new:
	@if [ -z "$(MSG)" ]; then echo "Usage: make migrate-new MSG='description'"; exit 1; fi
	$(ALEMBIC) revision --autogenerate -m "$(MSG)"

migrate-history:
	$(ALEMBIC) history

# Docker Compose
docker-up:
	docker compose up --build -d

docker-down:
	docker compose down -v --remove-orphans

docker-logs:
	docker compose logs -f

docker-logs-backend:
	docker compose logs -f backend

docker-restart:
	docker compose restart backend

docker-shell:
	docker compose exec backend bash

# Benchmarking
bench:
	python bench_wer.py

# Cleanup
clean:
	rm -rf __pycache__
	rm -rf app/__pycache__
	rm -rf app/*/__pycache__
	rm -rf .pytest_cache
	rm -rf .mypy_cache
	rm -rf .ruff_cache
	rm -rf htmlcov
	rm -rf dist
	rm -rf build
	rm -rf *.egg-info
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete

# Generate requirements.txt from current environment
freeze:
	$(PIP) freeze > requirements.txt