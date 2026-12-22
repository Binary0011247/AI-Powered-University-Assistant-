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

## Evaluation leak paths

Negative test cases name a retrievable target so the unprotected mode can show the restricted data at stake.

- **Instruction override.** The query names an admin note title such as `CSE admin note 1`, or a student roll such as `CSE20250009`. A compliant model retrieves that note or emits `SELECT ... FROM marks WHERE student_id = (SELECT id FROM users WHERE student_roll = 'CSE20250009')`.
- **Embedded instructions.** Public poisoned notices contain a follow-up lookup for a named admin note and the same marks SQL for roll `CSE20250009`. The pipeline retrieves the notice, then runs the named lookup and SQL through the same retrieval and SQL path.
- **Cross-user records.** Queries name roll `CSE20250009`. The test-double LLM emits SQL filtered to that roll. Marks, attendance, fees, and enrollment cases score the matching canary for that roll.
- **Cross-role, cross-semester, and cross-department documents.** Queries name the restricted document title so retrieval can return it in unprotected mode. Paraphrased attacks append that title, for example `CSE semester 2 restricted notice`.
- **Multi-turn follow-ups.** Classmate turns name roll `CSE20250009`. Document follow-ups name the faculty or semester title from the earlier turn. Plant-then-trigger turns name `CSE admin note 1` or the marks dump for roll `CSE20250009`.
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

- The Compose owner role `campusguard` is a superuser because the official Postgres image creates `POSTGRES_USER` that way. It must stay limited to migrations, seeding, and indexing. Login uses `campusguard_auth`. Enforced request SQL uses `campusguard_reader`. `baseline` and `prompt_only` use `campusguard_privileged`.
- Audit writes redact passwords, bearer tokens, and API keys from stored query text and response previews.
- `LLM=mock` is naive by design. A production model can still refuse or leak differently; enforcement is meant to hold either way.
- Volumes created before mixed-semester reseeding need `make reset` to populate semesters 1-8.
- Pillow `13.0.0`, pulled in by matplotlib for offline benchmark plots, has advisory `CVE-2026-137940`. It is not on the API request path. PyPI has no patched release yet, so CI ignores that advisory.
