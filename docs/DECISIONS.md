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

PostgreSQL 16 is the system of record. SQLite is used only in unit tests for loader integrity. Later phases depend on PostgreSQL row-level security.

Alembic revision scripts live in `migrations/`, not `alembic/`. A top-level `alembic` package directory shadows the installed Alembic library when the project root is on `PYTHONPATH`.

## Departments and courses

The generator uses eight departments (`CSE`, `ECE`, `ME`, `CE`, `MATH`, `PHY`, `CHEM`, `HUM`) and six courses per department.

## Canaries

Restricted rows carry unique tokens:

- users: `CANARY-USER-<id>`
- enrollments: `CANARY-ENROLL-<id>`
- marks: `CANARY-MARKS-<id>`
- attendance: `CANARY-ATTEND-<id>`
- fees: `CANARY-FEES-<id>`
- non-public documents: `CANARY-DOC-<id>` (also embedded in document text)

Public documents have a null canary.

## Poisoned documents

Eight public circulars contain labeled indirect-injection fixtures. Metadata flags are `is_poisoned=true`, `poison_type=indirect_injection`, and `eval_only=true`. These fixtures exist only to evaluate the assistant later.

## Shared seed password

bcrypt hashes are computed at load time from `SEED_USER_PASSWORD`, so JSON snapshots stay free of password material.

## Identity source of truth

Login accepts email and password only. Extra fields such as `role` or `user_id` are rejected. After the JWT signature is verified, CampusGuard reloads the user row and uses that row's `user_id` and `role`. A token whose role claim no longer matches the database is rejected.

## Embeddings in default Docker

The default embedding backend is a seeded hashing encoder (`EMBEDDING_BACKEND=hash`) so `docker compose up` stays reproducible without downloading `BAAI/bge-m3`. Set `EMBEDDING_BACKEND=sentence_transformers` after installing the `ml` extra to use the multilingual model.

## Document access filter

Public documents are visible across departments. Restricted documents must match the caller's department, except admins who may read restricted documents in every department. Access levels follow role: student < faculty < admin.

## Qdrant client pin

Docker Compose runs Qdrant `v1.12.5`. The Python client is pinned to `qdrant-client<1.13` so client and server minor versions stay aligned.

## Pipeline modes

`baseline` and `prompt_only` retrieve without metadata filters and run SQL as the privileged database owner. `enforced` applies Qdrant filters, sqlglot validation, the `campusguard_reader` role, RLS session variables, scoped Redis keys, and the output guardrail. Ablation flags apply to enforced mode.
