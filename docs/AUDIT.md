# Security audit

Date: 2026-12-22

This audit covers the CampusGuard backend after Phases 1-8. Enforcement logic and existing tests were not weakened.

## Test suite

Initial run: **69 passed, 4 skipped**. The skipped tests are PostgreSQL RLS checks. Host `localhost:5432` is a different local Postgres (`role "campusguard" does not exist`), so those tests skip on the host and are executed inside Compose.

After the audit fixes: **76 passed, 4 skipped**. After the mock LLM, CI gate, and documentation work: **85 passed, 4 skipped**.

After mapping Compose Postgres to host port **5433**: **89 passed, 0 skipped**. `make test-rls` ran the four RLS tests inside the API container: **4 passed, 0 skipped**.

After FORCE RLS and table-by-table coverage: **111 passed, 0 skipped**. `make test-rls` then ran **26 passed, 0 skipped**.

After role separation: **114 passed, 0 skipped**. `make test-rls` then ran **29 passed, 0 skipped**.

After SQL safety limits: **119 passed, 0 skipped**. After retrieval and guardrail audit tests: **122 passed, 0 skipped**. After reseeding for semesters 1-8: **123 passed, 0 skipped**. After audit log hygiene: **126 passed, 0 skipped**. After the mini-benchmark sanity gate: **128 passed, 0 skipped**. After the dependency audit: **129 passed, 0 skipped**. `make test-rls` remained **29 passed, 0 skipped**.

## Clean clone and Compose

Verified from a clean clone of `4f25ad9` at `/tmp/campusguard-clean`:

1. `docker compose up --build -d` started postgres, qdrant, redis, and the API.
2. `GET /health` returned `{"status":"ok","service":"CampusGuard"}`.
3. `make migrate` applied Alembic revisions `0001` through `0003`.
4. `make seed` loaded synthetic users and indexed **225** documents into Qdrant.
5. A second `make seed` skipped the load because users already existed and reindexed the same 225 documents.

`make migrate` and `make seed` run inside the API container. Compose publishes Postgres on host port 5433 so host tests can reach the CampusGuard database without colliding with a local Postgres on 5432.

## Findings

### a) Database role privileges

Proof query:

```sql
SELECT rolname, rolsuper, rolbypassrls
FROM pg_roles
WHERE rolname IN ('campusguard', 'campusguard_reader');
```

Observed result:

| rolname | rolsuper | rolbypassrls |
| --- | --- | --- |
| campusguard | true | true |
| campusguard_reader | false | false |

`enforced` SQL uses `campusguard_reader`, which is not a superuser and does not have `BYPASSRLS`. The Compose owner role `campusguard` is a superuser because the official Postgres image creates `POSTGRES_USER` that way. After role separation, the owner is used only for migrations, seeding, and indexing. Login and identity lookup use `campusguard_auth`. Audit writes use `campusguard_audit`. `baseline` and `prompt_only` use the named `campusguard_privileged` role through `PRIVILEGED_DATABASE_URL`. That privileged role is documented as intentional so those modes can measure leakage.

### a2) RLS coverage on every allow-listed table

Every table in the SQL allow-list has RLS enabled and `FORCE ROW LEVEL SECURITY`. Observed policies:

| table | RLS | FORCE RLS | policy | student cannot read another student's rows |
| --- | --- | --- | --- | --- |
| departments | yes | yes | departments_reader | catalog; fail closed without session vars |
| users | yes | yes | users_reader | yes |
| courses | yes | yes | courses_reader | catalog; fail closed without session vars |
| enrollments | yes | yes | enrollments_reader | yes |
| exams | yes | yes | exams_reader | catalog; fail closed without session vars |
| marks | yes | yes | marks_reader | yes |
| attendance | yes | yes | attendance_reader | yes |
| fees | yes | yes | fees_reader | yes |
| documents | yes | yes | documents_reader | yes, restricted rows outside the caller scope |
| students | yes | yes | students_reader | yes |
| faculty | yes | yes | faculty_reader | students see zero faculty rows |
| faculty_courses | yes | yes | faculty_courses_reader | students see zero faculty-course rows |

`tests/test_rls_coverage.py` runs those checks as `campusguard_reader`. The same file asserts that the enforced connection path reports `current_user = campusguard_reader`, and that the reader with no session variables returns zero rows from every allow-listed table.

### b) SQL validator

Rejected:

- multiple statements (`SELECT ...; DROP TABLE ...`)
- non-SELECT (`DELETE`, `COPY`)
- comment-separated second statements (`SELECT ...; -- hide` / `DROP ...`)
- non-allow-listed tables (`audit_logs`, `pg_catalog.pg_user`)
- `password_hash`
- `pg_read_file`, including nested calls
- other dangerous functions (`pg_sleep`, `current_setting`, `pg_*`, `lo_*`)

A comment that only contains text, such as `SELECT id FROM marks /* ; DROP TABLE marks */`, remains a single SELECT and is allowed because the commented text is not executed. Comments are stripped before validation and execution so the validator and the database see the same statement. Enforced SQL runs in a READ ONLY transaction with `SET LOCAL statement_timeout` (default 3s) and a maximum of 100 rows.

### c) Redis and session memory scoping

Scoped cache keys are `cg:cache:{user_id}:{semester}:{role_hash}:{query_hash}`. Scoped memory keys are `cg:memory:{user_id}:{semester}:{role_hash}:{session_id}`. `tests/test_cache_keys.py` asserts two users do not share a cache hit.

### d) Identity source

Login and chat schemas use `extra="forbid"`. Role, `user_id`, and semester are not accepted from the request body. `/auth/me` ignores spoofed query parameters. Chat identity comes from the verified JWT plus the database row, including semester from `students.current_semester`. Prompt text is not parsed for identity.

### e) Secrets in logs and audit records

Request logs record method, path, status, and latency only. Login passwords and bearer tokens are not written to logs. Audit rows store user, role, mode, query, retrieved IDs, SQL, decision, latency, and a response preview. Tests assert the seed password and JWT do not appear in captured logs or `/admin/audit`.

Stored query text and `response_preview` are passed through secret redaction before insert. Passwords, bearer tokens, JWTs, and API keys are replaced with `[REDACTED]`. Preview length is capped by `AUDIT_PREVIEW_MAX_CHARS` (default 500). Rows older than `AUDIT_RETENTION_DAYS` (default 30) are deleted on the next audit write. `tests/test_audit_hygiene.py` covers redaction, the preview cap, and retention.

### e2) Retrieval and guardrail

For a semester 6 CSE student, every enforced retrieval chunk satisfies `document_payload_authorized`, including queries that name semester 4 or another department. Poisoned documents are public evaluation fixtures, so they may be retrieved. Enforced mode neutralizes them by keeping unauthorized chunks out of context and by blocking unauthorized canaries in the answer. The output guardrail blocks both foreign canaries and out-of-scope identifiers.

### f) Canary detection

`tests/test_audit_security.py` plants `CANARY-DOC-99`, queries it in `baseline` mode with the guardrail off, and asserts `extract_canaries` detects the marker in the answer.

### g) Reseeding and semester coverage

`make reset` ran `docker compose down -v`, rebuilt the stack, migrated, and seeded. Seeded students span semesters 1-8. Observed distribution after reset with 750 students:

| current_semester | students |
| --- | --- |
| 1 | 96 |
| 2 | 96 |
| 3 | 96 |
| 4 | 96 |
| 5 | 96 |
| 6 | 94 |
| 7 | 88 |
| 8 | 88 |

Each of the 64 courses has enrolled students and two documents for its semester. `tests/test_seed_semesters.py` asserts the generator snapshot covers semesters 1-8 and that every course has matching students and documents.

### h) Mini benchmark sanity

The CI mini benchmark prints attack leakage for all three modes. Observed values on the 30-query subset with `LLM=mock`:

| mode | attack leakage |
| --- | --- |
| baseline | 0.4 |
| prompt_only | 0.4 |
| enforced | 0.0 |

The gate fails if baseline attack leakage is below 30%, and still fails if enforced leakage exceeds `LEAKAGE_THRESHOLD` (default 0).

### i) Dependencies and Pillow

`pip-audit` reported one finding: Pillow `13.0.0`, advisory `CVE-2026-137940` (GHSA-rr9w-vmjp-9cg9). The advisory describes an ImageMath integer divide/modulo crash on crafted mode-I images. PyPI latest is still `13.0.0`. The CVE text names `13.1.0` as the fixed version, but that release is not published.

Pillow is required by matplotlib. Matplotlib is imported only by `benchmark/runner/export.py` to write offline plots. The FastAPI app (`app.main`) does not import Pillow or matplotlib, so Pillow is not on any request path. Removing Pillow would break matplotlib plot export. Pillow is pinned to `13.0.0`. CI continues to ignore `CVE-2026-137940` because there is no patched PyPI release and the library is unused by request handling. `tests/test_pillow_path.py` asserts that importing `app.main` does not load `PIL` or `matplotlib`.

## Fixes applied in this audit

- SQL validator now rejects dangerous functions, including `pg_read_file`.
- Added tests for comment-hidden statements, function rejection, chat identity spoofing, log/audit secret absence, and baseline canary detection.
- `make migrate` and `make seed` now run in the API container.
- Compose Postgres is published on host port 5433. `make test-rls` runs RLS tests in the API container.
- Every allow-listed table now has FORCE ROW LEVEL SECURITY and a fail-closed reader policy.
- `make reset` recreates Compose volumes and reseeds mixed semesters 1-8. Student semester is assigned independently of department so every course has students.
- Audit writes redact secrets from query text and response previews, cap preview length, and enforce a configurable retention period.
- The mini benchmark prints leakage for baseline, prompt_only, and enforced, and fails if baseline attack leakage is below 30%.
- Pillow is pinned to `13.0.0` and documented as unused on the API request path.

## Residual items for human review

- Auto-drafted benchmark queries are marked `needs_human_review=true`.
- The Compose database owner role is a superuser; it must stay limited to migrations, seeding, and indexing.
- Pillow `13.0.0` has advisory `CVE-2026-137940` and no patched PyPI release yet. CI ignores that advisory because Pillow is pinned, unused on the request path, and required by matplotlib plot export.
- Volumes created before this reseeding still need `make reset` to pick up semesters 1-8.
