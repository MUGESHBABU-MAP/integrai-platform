"""Command-line entry point for the IntegrAI dataset preparation pipeline."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from integrai_ml.pipeline import (
    DEFAULT_PROCESSED_DIR,
    DEFAULT_RAW_PATH,
    DEFAULT_REPORTS_DIR,
    DEFAULT_SPLITS_DIR,
    run_pipeline,
)
from integrai_ml.splitting import DEFAULT_SEED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="integrai-ml",
        description="Deterministic IntegrAI dataset audit, cleaning, validation and splitting.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser(
        "prepare",
        help="Audit, clean, validate and split the raw dataset without modifying it.",
    )
    prepare.add_argument("--raw", type=Path, default=DEFAULT_RAW_PATH)
    prepare.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    prepare.add_argument("--splits-dir", type=Path, default=DEFAULT_SPLITS_DIR)
    prepare.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    prepare.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "prepare":
        try:
            result = run_pipeline(
                raw_path=args.raw,
                processed_dir=args.processed_dir,
                splits_dir=args.splits_dir,
                reports_dir=args.reports_dir,
                seed=args.seed,
            )
        except (OSError, ValueError, RuntimeError) as error:
            print(f"integrai-ml: error: {error}", file=sys.stderr)
            return 1
        counts = result.counts
        print("IntegrAI dataset preparation complete")
        print(
            "Source records: "
            f"{counts['source_records']} | validated triage: {counts['validated_triage']} | "
            f"quarantined: {counts['quarantined']} | "
            f"unrelated policy: {counts['unrelated_policy']} | "
            f"validation failures: {counts['validation_failed']}"
        )
        print(
            f"Splits (seed {result.seed}): "
            f"train={result.split_counts['train']}, "
            f"validation={result.split_counts['validation']}, "
            f"test={result.split_counts['test']} | leakage_free={result.leakage_free}"
        )
        print(f"Raw SHA-256 unchanged: {result.raw_hash_unchanged} ({result.raw_sha256_after})")
        print(f"Processed: {result.processed_dir}")
        print(f"Splits: {result.splits_dir}")
        print(f"Reports: {result.reports_dir}")
        return 0
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
