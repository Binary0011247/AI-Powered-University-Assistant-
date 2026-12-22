"""Phase 1 repository layout checks."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_PATHS = [
    "app/api",
    "app/auth",
    "app/rag",
    "app/sql",
    "app/cache",
    "app/guardrails",
    "app/llm",
    "app/audit",
    "app/config",
    "data/generator",
    "data/seeds",
    "benchmark/queries",
    "benchmark/schema",
    "benchmark/runner",
    "benchmark/metrics",
    "benchmark/reports",
    "tests",
    "docs",
    "docker",
    ".github/workflows",
    "pyproject.toml",
    "Dockerfile",
    "docker-compose.yml",
    "Makefile",
    ".env.example",
    ".gitignore",
    "README.md",
    "LICENSE",
]


def test_required_paths_exist() -> None:
    missing = [path for path in REQUIRED_PATHS if not (ROOT / path).exists()]
    assert missing == []
