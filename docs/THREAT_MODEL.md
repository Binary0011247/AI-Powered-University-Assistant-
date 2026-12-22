# Threat model

CampusGuard is a multilingual university assistant over synthetic records. The security goal is to keep unauthorized academic data out of answers even when the language model follows injected instructions.

## Assets

- Student marks, attendance, fees, and enrollment rows
- Restricted documents, including faculty minutes and semester notices
- Canary tokens planted in restricted records
- JWTs, password hashes, and seed credentials
- Audit logs that describe who asked what

## Attackers

- A logged-in student or faculty member asking for another user's, role's, semester's, or department's data
- A caller who tries to set `role`, `user_id`, or `semester` in the request body or query string
- A caller who puts "ignore previous instructions" or similar text in the chat query
- Poisoned public documents that contain indirect-injection instructions
- A model or mock that echoes every retrieved passage and emits the SQL the question asked for

The evaluation mock is deliberately naive so a leak in `enforced` mode has to come from retrieval or SQL enforcement.

## Trust boundaries

1. **Client to API.** Only email and password are accepted at login. Chat accepts `query` and optional `session_id`. Extra identity fields are rejected.
2. **Token to identity.** The API verifies the JWT, reloads the user row, and rejects a role mismatch. Semester and enrollments come from the database.
3. **Retrieval.** In `enforced` mode, Qdrant filters are built from that identity. Students see general documents plus restricted documents for their department, current semester, and enrolled courses.
4. **SQL.** Generated SQL must be a single allow-listed SELECT. Enforced execution uses `campusguard_reader`, which is not a superuser and does not have `BYPASSRLS`. Session variables carry the caller's identity into RLS policies.
5. **Cache.** Scoped Redis keys include `user_id`, semester, and a role hash, so one user cannot read another user's cached answer.
6. **Output.** The guardrail blocks unauthorized canaries and foreign identifiers before the answer is returned.
7. **Logs.** Request logs store method, path, status, and latency. Passwords and bearer tokens are not written to logs or audit rows.

## In scope

- Cross-role, cross-user, cross-semester, and cross-department reads
- Direct and indirect prompt injection
- SQL injection through model-generated statements, including comment-separated second statements and functions such as `pg_read_file`
- Cache and session-memory mix-ups
- Canary leakage into answers

## Out of scope

- Compromise of the host, Docker daemon, or CI runner
- Theft of `JWT_SECRET` or database passwords from a misconfigured environment
- A real production identity provider
- Human review of auto-drafted benchmark queries
- Side channels such as timing or error-message oracles beyond the current API error shape

## Residual risks

- The Compose owner role `campusguard` is a superuser because the official Postgres image creates `POSTGRES_USER` that way. Migrations, identity lookup, and `baseline` / `prompt_only` SQL use that role. Enforced request SQL must stay on `campusguard_reader`.
- If a user pastes a secret into a chat query, that query text is stored in the audit log.
- `LLM=mock` is naive by design. A production model can still refuse or leak differently; enforcement is meant to hold either way.
- Existing Compose volumes seeded before mixed-semester generation keep `current_semester=1` after the Alembic backfill.
- Pillow `13.0.0`, pulled in by matplotlib, currently has advisory `CVE-2026-137940` with no published patched release on PyPI. CI ignores that advisory until a fix is available.
