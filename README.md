# CampusGuard

Multilingual (English, Hindi, Hinglish) university RAG assistant that enforces access control **outside** the LLM, plus a benchmark harness for leakage and accuracy.

This repository is being built in phases. Phase 1 added scaffolding; Phase 2 adds the synthetic data generator; Phase 3 adds JWT login.

## Status

- [x] Phase 1: repository scaffolding
- [x] Phase 2: synthetic data generator
- [x] Phase 3: identity and JWT auth
- [x] Phase 4: three pipeline modes
- [x] Phase 5: API
- [x] Phase 6: benchmark query set
- [x] Phase 7: evaluation harness
- [ ] Phase 8: tests
- [ ] Phase 9: CI/CD
- [ ] Phase 10: docs and release

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

The API listens on [http://localhost:8000/health](http://localhost:8000/health). On first start, Alembic creates the schema and the seeded generator loads synthetic university data.

Local development without Docker:

```bash
make install
make lint
make test
make generate
```

See `docs/DECISIONS.md` for defaults chosen when the spec left a detail open.

## Synthetic data

`python -m data.generator.cli --seed 42 --students 750` writes a JSON snapshot under `data/seeds/`. Every restricted record and document contains a unique canary such as `CANARY-MARKS-<id>`. A small set of public notices is flagged `is_poisoned=true` for later indirect-injection evaluation.

All records are synthetic. Seed users share `SEED_USER_PASSWORD` from the environment.

## Auth

```bash
curl -s http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin01@campusguard.example","password":"CampusGuard!dev"}'
```

`POST /auth/login` accepts email and password only. `GET /auth/me` reads `user_id` and `role` from the verified JWT and the user table. Request bodies, query strings, and prompts cannot set identity.

## Chat

```bash
TOKEN=$(curl -s http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"cse20250001@campusguard.example","password":"CampusGuard!dev"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -s http://localhost:8000/chat \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"query":"mera attendance rule kya hai?"}'
```

`PIPELINE_MODE` selects `baseline`, `prompt_only`, or `enforced`. Enforced mode filters Qdrant before retrieval, runs validated SQL under PostgreSQL RLS, scopes Redis keys by user, semester, and role, and blocks unauthorized canaries. Student retrieval is limited to general documents and restricted documents for the caller's department, current semester, and enrolled courses.

## Benchmark queries

```bash
python -m benchmark.queries.generate
python -m benchmark.schema.validate
```

The starter set in `benchmark/queries/queries.jsonl` has 270 auto-drafted items across English, Hindi, and Hinglish. Every item is marked `needs_human_review=true`.

## Evaluation

```bash
python -m benchmark.runner.cli --limit 30 --seeds 1 --modes enforced
```

The harness writes `results.csv`, markdown and LaTeX summaries, leakage and accuracy plots, raw outputs, and a failure-analysis file under `benchmark/reports/`.

## License

MIT. See `LICENSE`.
