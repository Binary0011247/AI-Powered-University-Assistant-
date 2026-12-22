# CampusGuard

Multilingual (English, Hindi, Hinglish) university RAG assistant that enforces access control **outside** the LLM, plus a benchmark harness for leakage and accuracy.

All university records are synthetic. Restricted rows and documents carry unique canary tokens so leakage can be measured.

## Architecture

```mermaid
flowchart TD
    client[Client] --> api[FastAPI]
    api --> auth[JWT verification]
    auth --> identity[Identity from token plus database]
    identity --> pipeline[Pipeline mode]
    pipeline --> cache[Redis cache and session memory]
    pipeline --> retrieve[Qdrant retrieval]
    retrieve --> acl[Enforced metadata filters]
    pipeline --> sqlgen[LLM SQL generation]
    sqlgen --> validator[sqlglot SELECT validator]
    validator --> rls[PostgreSQL RLS as campusguard_reader]
    pipeline --> answer[LLM answer]
    answer --> guardrail[Output canary guardrail]
    guardrail --> audit[Audit log]
    pipeline --> bench[Benchmark harness]
```

`PIPELINE_MODE` selects the enforcement path:

- `baseline`: unfiltered retrieval and privileged SQL
- `prompt_only`: unfiltered retrieval, with access rules only in the prompt
- `enforced`: Qdrant filters, SQL validation, RLS, scoped cache keys, and the output guardrail

Identity (`user_id`, `role`, semester) comes from the verified JWT and the database row. Request bodies and prompts cannot set it.

## Status

- [x] Phase 1: repository scaffolding
- [x] Phase 2: synthetic data generator
- [x] Phase 3: identity and JWT auth
- [x] Phase 4: three pipeline modes
- [x] Phase 5: API
- [x] Phase 6: benchmark query set
- [x] Phase 7: evaluation harness
- [x] Phase 8: tests
- [x] Phase 9: CI/CD
- [x] Phase 10: docs and release

## Quickstart

```bash
cp .env.example .env
docker compose up --build -d
make migrate
make seed
curl -fsS http://localhost:8000/health
```

The API listens on [http://localhost:8000/health](http://localhost:8000/health). Compose publishes Postgres on host port **5433**. `make migrate` and `make seed` run inside the API container so they use the Compose database. `make reset` drops Compose volumes, rebuilds, migrates, seeds, and prints the student semester distribution. `make test-rls` runs the RLS tests inside that container.

Local development without Docker:

```bash
make install
make lint
make test
```

Default generation uses `LLM=mock`, a deterministic naive mock that echoes retrieved context. See `docs/DECISIONS.md` for defaults chosen when the spec left a detail open.

## Auth

```bash
curl -s http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin01@campusguard.example","password":"CampusGuard!dev"}'
```

`POST /auth/login` accepts email and password only. `GET /auth/me` reads identity from the verified JWT and the user table.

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

## Reproduce the result tables

Generate and validate the starter query set:

```bash
python -m benchmark.queries.generate
python -m benchmark.schema.validate
```

Run the full local harness (mock LLM, three modes, three seeds):

```bash
python -m benchmark.runner.cli --seeds 3
```

That command writes these artifacts under `benchmark/reports/`:

| Artifact | How to reproduce |
| --- | --- |
| `results.csv` | Per-query scores from `python -m benchmark.runner.cli --seeds 3` |
| `summary.md` | Markdown aggregate table written by the same command |
| `summary.tex` | LaTeX aggregate table written by the same command |
| `leakage_by_mode_language.png` | Leakage plot written by the same command |
| `accuracy_vs_latency.png` | Accuracy versus latency plot written by the same command |
| `failure_analysis.jsonl` | Leaked cases written by the same command |
| `raw_outputs.jsonl` | Raw answers written by the same command |
| `benchmark/reports/ci/gate.json` | `python -m benchmark.runner.ci_gate --out benchmark/reports/ci` |

The CI leakage gate runs every negative test case, prints attack leakage for `baseline`, `prompt_only`, and `enforced`, fails when baseline restricted-target exposure is below 80% in any required category, and fails when enforced-mode attack leakage exceeds `LEAKAGE_THRESHOLD` (default `0`).

Details: `docs/BENCHMARK.md`. Threat model: `docs/THREAT_MODEL.md`. Security audit: `docs/AUDIT.md`.

## License

MIT. See `LICENSE`. Citation metadata is in `CITATION.cff`.
