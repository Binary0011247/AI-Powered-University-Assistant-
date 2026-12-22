"""CLI for generating and optionally loading synthetic university data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.config import get_settings
from app.sql.session import make_engine, session_scope
from data.generator.constants import DEFAULT_STUDENTS
from data.generator.generate import GeneratorConfig, generate_university
from data.generator.load import load_snapshot


def write_snapshot(snapshot: dict, output_dir: Path) -> Path:
    """Write the snapshot JSON to the seeds directory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"university_seed_{snapshot['meta']['seed']}.json"
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "seed": snapshot["meta"]["seed"],
        "counts": {key: len(value) for key, value in snapshot.items() if isinstance(value, list)},
        "synthetic": True,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate synthetic CampusGuard university data.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--students", type=int, default=DEFAULT_STUDENTS)
    parser.add_argument("--out", type=Path, default=Path("data/seeds"))
    parser.add_argument(
        "--load",
        action="store_true",
        help="Insert the snapshot into the database.",
    )
    parser.add_argument(
        "--if-empty",
        action="store_true",
        help="Skip database load when users already exist.",
    )
    parser.add_argument("--database-url", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    snapshot = generate_university(GeneratorConfig(seed=args.seed, student_count=args.students))
    path = write_snapshot(snapshot, args.out)
    print(f"Wrote synthetic snapshot to {path}")

    if args.load:
        settings = get_settings()
        engine = make_engine(args.database_url or settings.database_url)
        with session_scope(engine) as session:
            loaded = load_snapshot(
                session,
                snapshot,
                settings.seed_user_password,
                if_empty=args.if_empty,
            )
        if loaded:
            print("Loaded snapshot into the database.")
        else:
            print("Database already contains users; skip load.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
