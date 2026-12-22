.PHONY: install lint test test-rls format up down logs generate migrate seed health benchmark-generate benchmark-validate benchmark-run benchmark-ci

PYTHON ?= python3.11
VENV ?= .venv
BIN := $(VENV)/bin

install:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e ".[dev]"

lint:
	$(BIN)/ruff check app data benchmark tests
	$(BIN)/ruff format --check app data benchmark tests

format:
	$(BIN)/ruff check --fix app data benchmark tests
	$(BIN)/ruff format app data benchmark tests

test:
	$(BIN)/pytest

test-rls:
	docker compose exec -T \
		-e TEST_PRIVILEGED_DSN=postgresql://campusguard:campusguard_dev_only@postgres:5432/campusguard \
		-e TEST_READER_DSN=postgresql://campusguard_reader:campusguard_reader_dev_only@postgres:5432/campusguard \
		-e TEST_READER_SQLALCHEMY_URL=postgresql+psycopg://campusguard_reader:campusguard_reader_dev_only@postgres:5432/campusguard \
		-e TEST_AUTH_DSN=postgresql://campusguard_auth:campusguard_auth_dev_only@postgres:5432/campusguard \
		api pytest tests/test_rls.py tests/test_rls_coverage.py tests/test_role_separation.py -q

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api

migrate:
	docker compose exec -T api alembic upgrade head

generate:
	$(BIN)/python -m data.generator.cli --seed $${RANDOM_SEED:-42} --students $${STUDENT_COUNT:-750}

index:
	$(BIN)/python -m app.rag.index

seed: migrate
	docker compose exec -T api python -m data.generator.cli --seed $${RANDOM_SEED:-42} --students $${STUDENT_COUNT:-750} --load --if-empty
	docker compose exec -T api python -m app.rag.index

health:
	curl -fsS http://localhost:8000/health

benchmark-generate:
	$(BIN)/python -m benchmark.queries.generate

benchmark-validate:
	$(BIN)/python -m benchmark.schema.validate

benchmark-run:
	$(BIN)/python -m benchmark.runner.cli --limit 30 --seeds 1

benchmark-ci:
	$(BIN)/python -m benchmark.runner.ci_gate --out benchmark/reports/ci
