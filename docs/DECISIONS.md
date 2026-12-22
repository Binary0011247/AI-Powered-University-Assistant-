# Decisions

Assumptions made when the project spec left a detail open.

## Project name

The spec used the placeholder `[PROJECT_NAME]`. The implementation uses **CampusGuard**.

## Student count

The spec asks for 500-1000 students. The default is **750**, overridable with `STUDENT_COUNT`.

## Random seed

The default seed is **42** (`RANDOM_SEED`).

## Embeddings and LLM extras

`sentence-transformers` is an optional extra (`pip install -e ".[ml]"`) so Phase 1-2 installs stay lightweight. The default embedding model for later phases is `BAAI/bge-m3`.

## Synthetic passwords

All seeded users share `SEED_USER_PASSWORD` from the environment. This is for local demos only.

## Database

PostgreSQL 16 is the system of record. SQLite is not used, because later phases depend on row-level security.
