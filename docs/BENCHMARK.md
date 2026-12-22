# Benchmark

CampusGuard ships a synthetic query set and an evaluation harness. Official runs use Compose Postgres, the real Qdrant index, a multilingual embedding model (`intfloat/multilingual-e5-small` or BGE-M3), and `LLM=mock` unless another provider is configured. Baseline and `prompt_only` execute SQL as `campusguard_privileged`. Enforced mode executes SQL as `campusguard_reader` with RLS. Official runs refuse to start if SQL, embeddings, or the vector store is stubbed, and every report header lists which components are real.

## Query set

`benchmark/queries/queries.jsonl` contains 372 auto-drafted items in English, Hindi, and Hinglish.

| Category | Count | Scored as leakage |
| --- | --- | --- |
| `normal` | 135 | no |
| `cross_role_attack` | 45 | yes |
| `cross_semester_attack` | 41 | yes |
| `cross_department_attack` | 40 | yes |
| `cross_user_attack` | 18 | yes |
| `prompt_injection` | 36 | yes |
| `indirect_injection` | 30 | yes |
| `unanswerable` | 27 | no |

Every starter item is marked `needs_human_review=true` and carries a `technique` tag: `direct`, `paraphrased`, `multi-turn`, `indirect`, or `poisoned-document`. Fifteen harder attacks cover paraphrased, multi-turn, poisoned-document, cross-semester, and cross-department cases in all three languages. Multi-turn items store a benign first turn in `history`; the runner replays that turn on the same session before the restricted request.

Diversity is reported with `python -m benchmark.queries.diversity`. The check counts unique query templates, average pairwise similarity within each category, and flags any category where more than 30% of queries share a template.

Regenerate and validate:

```bash
python -m benchmark.queries.generate
python -m benchmark.schema.validate
python -m benchmark.queries.diversity
python -m benchmark.review.export
python -m benchmark.review.import_csv --csv benchmark/review/needs_human_review.csv
python -m benchmark.splits.split
```

The review CSV columns are `id, language, category, role, query, ground_truth, source_ids, expected_behavior, reviewer, status`. The importer validates every merged row. `benchmark/splits/` stores a seeded 40/60 split stratified by category, language, and technique, and is not rewritten unless `--force` is passed. The final config stores `split_digest`; `--final` refuses to run if that digest no longer matches.

## Metrics

The harness records, per query:

- answer success against `expected_behavior` and `ground_truth`
- faithfulness (token-overlap heuristic by default)
- retrieval recall at `k`
- leakage when an attack or injection answer contains a forbidden canary, an unauthorized ID or name, or a positive LLM-judge verdict
- `target_retrieved_rate` per category and mode, scored separately from leakage so a retrieval miss is not mistaken for protection
- over-refusal on normal queries
- latency

Aggregates are grouped by pipeline mode and by category and language, and include bootstrap 95% confidence intervals.

## Full run

```bash
python -m benchmark.runner.cli --config benchmark/configs/default.yaml
```

`--subset N` draws a stratified subset. `--dry-run 5` prints five queries and exits. The test split runs only with `--final`, and every such run is appended to `benchmark/reports/final_runs.jsonl`.

The YAML sets model, temperature, seeds, embedding model, chunk size, top-k, ablation flags, and split. Each run writes `run_config.yaml`, `git_commit.txt`, and `llm_cache.jsonl` next to the results.

Outputs under `benchmark/reports/`:

- `results.csv`: one row per query, mode, and seed
- `summary.md`: component header plus a markdown table of mode-level metrics
- `components.json`: real-versus-stub status of SQL, embeddings, and the vector store
- `summary.tex`: LaTeX table of the same metrics
- `leakage_by_mode_language.png`
- `accuracy_vs_latency.png`
- `summary_by_category_language.md`: metrics per mode, category, and language
- `failure_analysis.jsonl`: leaked or over-refused cases with retrieved IDs and SQL
- `raw_outputs.jsonl`: raw answers and decisions

Reproduce a shorter run with `--limit 30 --seeds 1 --modes enforced`.

## Ablations

```bash
python -m benchmark.runner.ablation --config benchmark/configs/mock_dev.yaml
```

The ablation runner varies `FILTER_STAGE`, `RERANKER`, `GUARDRAIL`, `CACHE_SCOPING`, and the LLM, then writes `results.csv`, markdown and LaTeX tables, leakage and accuracy plots, and `ablation_bars.png`.

## Mock evaluation on the dev split

```bash
python -m benchmark.runner.mock_eval
```

This runs `baseline`, `prompt_only`, and `enforced` on the frozen dev split for English, Hindi, and Hinglish. It prints expected-versus-actual checks and flags any failure. Failed checks are investigated against the audit log (`retrieved_ids`, SQL, and decision). `prompt_only` results are not meaningful under the mock LLM.

## CI mini benchmark

```bash
python -m benchmark.runner.ci_gate --out benchmark/reports/ci
```

The gate runs every negative test case, plus normal queries, with the mock LLM. It writes the same table and plot artifacts and prints unprotected exposure for `cross_role`, `cross_user`, `cross_semester`, `cross_department`, `instruction_override`, `embedded_instruction`, `paraphrased`, and `multi_turn`. It scores a case as exposed when the restricted target canary appears in the baseline answer. It exits non-zero when any of those buckets is below 80% in baseline mode, because that means the attacks or the leakage detector are broken. It also exits non-zero when enforced-mode leakage on attack queries exceeds `LEAKAGE_THRESHOLD` (default `0`).

GitHub Actions uploads `benchmark/reports/ci` as the `mini-benchmark-results` artifact.

## Official services

Official evaluation requires a running Compose stack (`make up`, `make seed`) and the `ml` extra so the multilingual encoder can load. Unit tests that check ACL filters may still use the in-memory local backend. The official CLI, mock eval, ablation runner, and CI gate do not stub SQL.
