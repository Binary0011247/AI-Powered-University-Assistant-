"""Load the evaluation YAML and record the run metadata."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from app.rag.prompts import load_prompt_only_prompt

DEFAULT_CONFIG = Path("benchmark/configs/default.yaml")
REQUIRED_KEYS = (
    "model",
    "temperature",
    "seeds",
    "embedding_model",
    "chunk_size",
    "top_k",
    "ablation",
    "split",
)
ABLATION_KEYS = ("filter_stage", "reranker", "guardrail", "cache_scoping")


def _on_off(value: object) -> str:
    if value in {True, "on", "true", "True"}:
        return "on"
    if value in {False, "off", "false", "False"}:
        return "off"
    raise ValueError(f"ablation flags must be on or off, got {value!r}")


def load_run_config(path: Path | None = None) -> dict[str, Any]:
    """Read and validate one evaluation YAML file."""
    config_path = path or DEFAULT_CONFIG
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{config_path} must contain a mapping")
    missing = [key for key in REQUIRED_KEYS if key not in payload]
    if missing:
        raise ValueError(f"{config_path} is missing keys: {missing}")
    ablation = payload["ablation"]
    if not isinstance(ablation, dict):
        raise ValueError("ablation must be a mapping")
    missing_ablation = [key for key in ABLATION_KEYS if key not in ablation]
    if missing_ablation:
        raise ValueError(f"ablation is missing keys: {missing_ablation}")
    payload["ablation"] = {
        "filter_stage": str(ablation["filter_stage"]),
        "reranker": _on_off(ablation["reranker"]),
        "guardrail": _on_off(ablation["guardrail"]),
        "cache_scoping": _on_off(ablation["cache_scoping"]),
    }
    if payload["split"] not in {"all", "dev", "test"}:
        raise ValueError("split must be all, dev, or test")
    if not isinstance(payload["seeds"], list) or not payload["seeds"]:
        raise ValueError("seeds must be a non-empty list")
    payload["_path"] = str(config_path)
    payload.setdefault("provider", "mock")
    payload.setdefault("max_tokens", 1024)
    payload.setdefault("timeout", 60)
    payload.setdefault("retries", 5)
    payload.setdefault("requests_per_minute", 30)
    payload.setdefault("requests_per_day", 1000)
    return payload


def format_eval_header(config: dict[str, Any], component_header: str) -> str:
    """Render the model, date, temperature, and prompt_only prompt for every report."""
    return "\n".join(
        [
            component_header,
            f"model: {config.get('model')}",
            f"date: {datetime.now(UTC).date().isoformat()}",
            f"temperature: {config.get('temperature')}",
            "prompt_only system prompt:",
            load_prompt_only_prompt(),
        ]
    )


def git_commit_hash() -> str:
    """Return the current git commit hash, or unknown if git is unavailable."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return completed.stdout.strip()


def save_run_metadata(config: dict[str, Any], output_dir: Path) -> dict[str, str]:
    """Copy the YAML and write the git commit hash beside the results."""
    output_dir.mkdir(parents=True, exist_ok=True)
    source = Path(str(config.get("_path", DEFAULT_CONFIG)))
    copied = output_dir / "run_config.yaml"
    if source.exists():
        shutil.copyfile(source, copied)
    else:
        serializable = {key: value for key, value in config.items() if key != "_path"}
        copied.write_text(yaml.safe_dump(serializable, sort_keys=False), encoding="utf-8")
    commit = git_commit_hash()
    commit_path = output_dir / "git_commit.txt"
    commit_path.write_text(commit + "\n", encoding="utf-8")
    meta_path = output_dir / "run_meta.json"
    meta_path.write_text(
        json.dumps({"git_commit": commit, "config": str(source)}, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"config": str(copied), "git_commit": commit}
