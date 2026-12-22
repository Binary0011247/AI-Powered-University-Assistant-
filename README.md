# CampusGuard

Multilingual (English, Hindi, Hinglish) university RAG assistant that enforces access control **outside** the LLM, plus a benchmark harness for leakage and accuracy.

This repository is being built in phases. Phase 1 added scaffolding; Phase 2 adds the synthetic data generator.

## Status

- [x] Phase 1: repository scaffolding
- [x] Phase 2: synthetic data generator
- [ ] Phase 3: identity and JWT auth
- [ ] Phase 4: three pipeline modes
- [ ] Phase 5: API
- [ ] Phase 6: benchmark query set
- [ ] Phase 7: evaluation harness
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

## License

MIT. See `LICENSE`.
