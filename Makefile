.PHONY: install lint test test-rls format up down reset logs generate migrate seed health benchmark-generate benchmark-validate benchmark-run benchmark-ci benchmark-review-export benchmark-review-import benchmark-split

PYTHON ?= python3.11
VENV ?= .venv
BIN := $(VENV)/bin

install:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e ".[dev,ml]"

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

reset:
	docker compose down -v
	docker compose up --build -d
	@ok=0; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do \
		if docker compose exec -T api curl -fsS http://localhost:8000/health >/dev/null; then ok=1; break; fi; \
		sleep 3; \
	done; \
	if [ $$ok -ne 1 ]; then echo "API did not become healthy"; exit 1; fi
	$(MAKE) migrate
	$(MAKE) seed
	docker compose exec -T postgres psql -U campusguard -d campusguard -c "SELECT current_semester, COUNT(*) FROM students GROUP BY current_semester ORDER BY current_semester;"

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

benchmark-diversity:
	$(BIN)/python -m benchmark.queries.diversity

benchmark-review-export:
	$(BIN)/python -m benchmark.review.export

benchmark-review-import:
	$(BIN)/python -m benchmark.review.import_csv

benchmark-split:
	$(BIN)/python -m benchmark.splits.split

benchmark-run:
	$(BIN)/python -m benchmark.runner.cli --limit 30 --seeds 1

benchmark-ci:
	$(BIN)/python -m benchmark.runner.ci_gate --out benchmark/reports/ci

benchmark-mock:
	$(BIN)/python -m benchmark.runner.mock_eval

benchmark-ablation:
	$(BIN)/python -m benchmark.runner.ablation --config benchmark/configs/mock_dev.yaml

benchmark-embed-compare:
	$(BIN)/python -m benchmark.runner.embed_compare
