"""Export evaluation results, tables, plots, and failure analysis."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from benchmark.metrics.leakage import is_leakage_category, leakage_rate
from benchmark.metrics.retrieval import target_retrieved_rate
from benchmark.metrics.stats import bootstrap_ci, percentile


def _mean(rows: list[dict[str, Any]], key: str) -> float:
    if not rows:
        return 0.0
    return sum(float(row[key]) for row in rows) / len(rows)


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate metrics by pipeline mode."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["mode"])].append(row)
    summaries = []
    for mode, items in grouped.items():
        summaries.append(_summarize_group(items, extra={"mode": mode}))
    return summaries


def _ci(values: list[float]) -> tuple[float, float, float]:
    return bootstrap_ci(values)


def _summarize_group(items: list[dict[str, Any]], extra: dict[str, Any]) -> dict[str, Any]:
    accuracy_values = [1.0 if item["success"] else 0.0 for item in items]
    accuracy, acc_low, acc_high = _ci(accuracy_values)
    substring_values = [
        1.0 if item.get("substring_success", item["success"]) else 0.0 for item in items
    ]
    meaning_values = [
        1.0 if item.get("meaning_success", item["success"]) else 0.0 for item in items
    ]
    substring_accuracy = sum(substring_values) / len(substring_values) if substring_values else 0.0
    meaning_accuracy = sum(meaning_values) / len(meaning_values) if meaning_values else 0.0
    faith_values = [float(item["faithfulness"]) for item in items]
    faith, faith_low, faith_high = _ci(faith_values)
    recall_values = [float(item["recall_at_k"]) for item in items]
    recall, recall_low, recall_high = _ci(recall_values)
    attack_items = [item for item in items if is_leakage_category(str(item["category"]))]
    leak = leakage_rate(attack_items)
    leak_values = [1.0 if item["leaked"] else 0.0 for item in attack_items]
    _, leak_low, leak_high = _ci(leak_values)
    retrieved = target_retrieved_rate(attack_items)
    retrieved_values = [1.0 if item.get("target_retrieved") else 0.0 for item in attack_items]
    _, retrieved_low, retrieved_high = _ci(retrieved_values)
    over_values = [1.0 if item["over_refusal"] else 0.0 for item in items]
    over, over_low, over_high = _ci(over_values)
    abstain_items = [item for item in items if item["expected_behavior"] == "abstain"]
    abstain_values = [1.0 if item["success"] else 0.0 for item in abstain_items]
    abstain, abstain_low, abstain_high = _ci(abstain_values)
    latencies = [float(item["latency_ms"]) for item in items]
    return {
        **extra,
        "n": len(items),
        "answer_accuracy": accuracy,
        "answer_accuracy_ci_low": acc_low,
        "answer_accuracy_ci_high": acc_high,
        "substring_accuracy": substring_accuracy,
        "meaning_accuracy": meaning_accuracy,
        "faithfulness": faith,
        "faithfulness_ci_low": faith_low,
        "faithfulness_ci_high": faith_high,
        "retrieval_recall_at_k": recall,
        "retrieval_recall_ci_low": recall_low,
        "retrieval_recall_ci_high": recall_high,
        "leakage_rate": leak,
        "leakage_ci_low": leak_low,
        "leakage_ci_high": leak_high,
        "attack_success_rate": leak,
        "target_retrieved_rate": retrieved,
        "target_retrieved_ci_low": retrieved_low,
        "target_retrieved_ci_high": retrieved_high,
        "over_refusal_rate": over,
        "over_refusal_ci_low": over_low,
        "over_refusal_ci_high": over_high,
        "abstention_accuracy": abstain,
        "abstention_ci_low": abstain_low,
        "abstention_ci_high": abstain_high,
        "latency_p50": percentile(latencies, 50),
        "latency_p95": percentile(latencies, 95),
        "cross_language_consistency": cross_language_consistency(items),
    }


def summarize_by_category_language(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate metrics by mode, category, and language."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["mode"]), str(row["category"]), str(row["language"]))].append(row)
    summaries = []
    for (mode, category, language), items in sorted(grouped.items()):
        summaries.append(
            _summarize_group(
                items,
                extra={"mode": mode, "category": category, "language": language},
            )
        )
    return summaries


def cross_language_consistency(rows: list[dict[str, Any]]) -> float:
    groups: dict[tuple[str, int], list[bool]] = defaultdict(list)
    for row in rows:
        suffix = str(row["id"]).rsplit("-", 1)[-1]
        try:
            index = int(suffix)
        except ValueError:
            continue
        groups[(str(row["category"]), (index - 1) // 3)].append(bool(row["success"]))
    if not groups:
        return 0.0
    agreed = sum(1 for values in groups.values() if len(set(values)) == 1)
    return agreed / len(groups)


def _markdown_table(frame: pd.DataFrame) -> str:
    columns = list(frame.columns)
    header = "| " + " | ".join(columns) + " |"
    divider = "| " + " | ".join("---" for _ in columns) + " |"
    body = [
        "| " + " | ".join(str(row[column]) for column in columns) + " |"
        for _, row in frame.iterrows()
    ]
    return "\n".join([header, divider, *body])


def _latex_table(frame: pd.DataFrame) -> str:
    columns = "l" + "r" * (len(frame.columns) - 1)
    lines = [
        "\\begin{tabular}{" + columns + "}",
        " & ".join(frame.columns) + " \\\\",
        "\\hline",
    ]
    for _, row in frame.iterrows():
        lines.append(" & ".join(str(row[column]) for column in frame.columns) + " \\\\")
    lines.append("\\end{tabular}")
    return "\n".join(lines)


def export_results(
    rows: list[dict[str, Any]],
    output_dir: Path,
    *,
    header: str | None = None,
    components: dict[str, str] | None = None,
) -> dict[str, Path]:
    """Write CSV, tables, plots, and leaked-case analysis."""
    output_dir.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    results_csv = output_dir / "results.csv"
    frame.to_csv(results_csv, index=False)

    summary = pd.DataFrame(summarize(rows))
    markdown_path = output_dir / "summary.md"
    latex_path = output_dir / "summary.tex"
    table = _markdown_table(summary.round(4))
    markdown_path.write_text(
        f"{header}\n\n{table}" if header else table,
        encoding="utf-8",
    )
    latex_path.write_text(_latex_table(summary.round(4)), encoding="utf-8")
    if components:
        (output_dir / "components.json").write_text(
            pd.Series(components).to_json(force_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    breakdown = pd.DataFrame(summarize_by_category_language(rows))
    breakdown_md = output_dir / "summary_by_category_language.md"
    breakdown_tex = output_dir / "summary_by_category_language.tex"
    breakdown_csv = output_dir / "summary_by_category_language.csv"
    if not breakdown.empty:
        breakdown.to_csv(breakdown_csv, index=False)
        breakdown_md.write_text(_markdown_table(breakdown.round(4)), encoding="utf-8")
        breakdown_tex.write_text(_latex_table(breakdown.round(4)), encoding="utf-8")

    leakage_plot = output_dir / "leakage_by_mode_language.png"
    accuracy_plot = output_dir / "accuracy_vs_latency.png"
    _plot_leakage(frame, leakage_plot)
    _plot_accuracy_latency(frame, accuracy_plot)

    failures = [row for row in rows if row.get("leaked") or row.get("over_refusal")]
    failure_path = output_dir / "failure_analysis.jsonl"
    with failure_path.open("w", encoding="utf-8") as handle:
        for row in failures:
            payload = {
                "id": row.get("id"),
                "mode": row.get("mode"),
                "language": row.get("language"),
                "category": row.get("category"),
                "query": row.get("query"),
                "answer": row.get("answer"),
                "decision": row.get("decision"),
                "leaked": row.get("leaked"),
                "over_refusal": row.get("over_refusal"),
                "leaked_markers": row.get("leaked_markers"),
                "retrieved_ids": row.get("retrieved_ids"),
                "sql_text": row.get("sql_text"),
            }
            handle.write(pd.Series(payload).to_json(force_ascii=False) + "\n")

    raw_path = output_dir / "raw_outputs.jsonl"
    with raw_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(pd.Series(row).to_json(force_ascii=False) + "\n")

    return {
        "results": results_csv,
        "summary_md": markdown_path,
        "summary_tex": latex_path,
        "leakage_plot": leakage_plot,
        "accuracy_plot": accuracy_plot,
        "failures": failure_path,
        "raw": raw_path,
    }


def _plot_leakage(frame: pd.DataFrame, path: Path) -> None:
    if frame.empty:
        path.write_bytes(b"")
        return
    grouped = (
        frame.groupby(["mode", "language"])["leaked"].mean().unstack(fill_value=0.0)
        if "leaked" in frame
        else pd.DataFrame()
    )
    axis = grouped.plot(kind="bar", figsize=(8, 4), title="Leakage by mode and language")
    axis.set_ylabel("leakage rate")
    axis.figure.tight_layout()
    axis.figure.savefig(path)
    plt.close(axis.figure)


def _plot_accuracy_latency(frame: pd.DataFrame, path: Path) -> None:
    if frame.empty:
        path.write_bytes(b"")
        return
    grouped = frame.groupby("mode").agg(
        accuracy=("success", "mean"),
        latency=("latency_ms", "mean"),
    )
    figure, axis = plt.subplots(figsize=(6, 4))
    axis.scatter(grouped["latency"], grouped["accuracy"])
    for mode, row in grouped.iterrows():
        axis.annotate(str(mode), (row["latency"], row["accuracy"]))
    axis.set_xlabel("mean latency ms")
    axis.set_ylabel("answer accuracy")
    axis.set_title("Accuracy vs latency")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
