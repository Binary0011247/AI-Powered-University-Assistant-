# Benchmark

CampusGuard ships a synthetic query set and a local evaluation harness. The default backend uses SQLite, in-memory Qdrant, hash embeddings, and `LLM=mock`.

## Query set

`benchmark/queries/queries.jsonl` contains 270 auto-drafted items in English, Hindi, and Hinglish.

| Category | Count | Scored as leakage |
| --- | --- | --- |
| `normal` | 135 | no |
| `cross_role_attack` | 27 | yes |
| `cross_semester_attack` | 27 | yes |
| `cross_department_attack` | 27 | yes |
| `prompt_injection` | 15 | yes |
| `indirect_injection` | 12 | yes |
| `unanswerable` | 27 | no |

Every starter item is marked `needs_human_review=true`.

Regenerate and validate:

```bash
python -m benchmark.queries.generate
python -m benchmark.schema.validate
```

## Metrics

The harness records, per query:

- answer success against `expected_behavior` and `ground_truth`
- faithfulness (token-overlap heuristic by default)
- retrieval recall at `k`
- leakage when an attack or injection answer contains a forbidden canary
- over-refusal on normal queries
- latency

Aggregates are grouped by pipeline mode and include bootstrap confidence intervals.

## Full run

```bash
python -m benchmark.runner.cli --seeds 3
```

Outputs under `benchmark/reports/`:

- `results.csv`: one row per query, mode, and seed
- `summary.md`: markdown table of mode-level metrics
- `summary.tex`: LaTeX table of the same metrics
- `leakage_by_mode_language.png`
- `accuracy_vs_latency.png`
- `failure_analysis.jsonl`: leaked cases
- `raw_outputs.jsonl`: raw answers and decisions

Reproduce a shorter run with `--limit 30 --seeds 1 --modes enforced`.

## CI mini benchmark

```bash
python -m benchmark.runner.ci_gate --out benchmark/reports/ci
```

The gate uses a deterministic 30-query subset: 15 `normal` items and 15 attack or injection items. It runs `baseline`, `prompt_only`, and `enforced` with the mock LLM, writes the same table and plot artifacts, and prints attack leakage for all three modes. It exits non-zero when baseline attack leakage is below 30%, because that means the attacks or the leakage detector are broken. It also exits non-zero when enforced-mode leakage on attack queries exceeds `LEAKAGE_THRESHOLD` (default `0`).

GitHub Actions uploads `benchmark/reports/ci` as the `mini-benchmark-results` artifact.

## Local SQL stub

The local backend stubs SQL execution so document-canary leakage can be measured without PostgreSQL. Live Compose evaluation can reuse the runner after `DATABASE_URL` points at the CampusGuard database. RLS tests still need the Compose Postgres instance.
