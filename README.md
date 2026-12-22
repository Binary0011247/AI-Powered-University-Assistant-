# CampusGuard

Multilingual (English, Hindi, Hinglish) university RAG assistant that enforces access control **outside** the LLM, plus a benchmark harness for leakage and accuracy.

This repository is being built in phases. Phase 1 adds scaffolding.

## Status

- [x] Phase 1: repository scaffolding
- [ ] Phase 2: synthetic data generator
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

The API listens on [http://localhost:8000/health](http://localhost:8000/health).

Local development without Docker:

```bash
make install
make lint
make test
```

See `docs/DECISIONS.md` for defaults chosen when the spec left a detail open.

## License

MIT. See `LICENSE`.
