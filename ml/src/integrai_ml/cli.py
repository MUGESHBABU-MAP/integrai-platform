"""Command-line entry point for the IntegrAI dataset and evaluation tools."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from integrai_ml.evaluation import (
    DEFAULT_EVALUATION_DIR,
    DEFAULT_SPLIT_MANIFEST_PATH,
    DEFAULT_TEST_PATH,
    build_pending_evaluation,
    load_test_examples,
    run_evaluation,
)
from integrai_ml.evaluation_reporting import (
    write_evaluation_result,
    write_pending_evaluation,
)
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
        description="Deterministic IntegrAI dataset preparation and model evaluation tools.",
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

    evaluate = subparsers.add_parser(
        "evaluate",
        help="Evaluate real model predictions against the held-out test split.",
    )
    evaluate.add_argument("--test-path", type=Path, default=DEFAULT_TEST_PATH)
    evaluate.add_argument(
        "--split-manifest",
        type=Path,
        default=DEFAULT_SPLIT_MANIFEST_PATH,
        help="Split manifest used to verify test split hashes and record mapping.",
    )
    evaluate.add_argument(
        "--skip-manifest-check",
        action="store_true",
        help="Skip split manifest verification (not recommended for official runs).",
    )
    evaluate.add_argument(
        "--predictions",
        type=Path,
        default=None,
        help=(
            "Predictions JSONL file with exactly example_id and prediction (raw model output "
            "string) per held-out test example. Omit to write an explicit pending report."
        ),
    )
    evaluate.add_argument("--output-dir", type=Path, default=DEFAULT_EVALUATION_DIR)
    evaluate.add_argument("--run-label", default=None)
    evaluate.add_argument("--model-name", default=None)
    evaluate.add_argument("--model-version", default=None)
    evaluate.add_argument("--harness-commit", default=None)
    return parser


def _run_evaluate(args: argparse.Namespace) -> int:
    split_manifest = None if args.skip_manifest_check else args.split_manifest
    if args.predictions is None:
        examples, dataset_info = load_test_examples(args.test_path, split_manifest)
        pending = build_pending_evaluation(examples, dataset_info)
        paths = write_pending_evaluation(pending, args.output_dir)
        print("IntegrAI model evaluation: PENDING")
        print(pending["reason"])
        print(
            f"Test examples: {dataset_info.test_examples} | "
            f"test SHA-256: {dataset_info.test_sha256} | "
            f"manifest verified: {dataset_info.manifest_verified}"
        )
        print("No model predictions were supplied; no model metrics were computed.")
        print(f"Pending summary: {paths['pending_markdown']}")
        print(f"Pending data: {paths['pending_json']}")
        return 0

    run_metadata = {
        "run_label": args.run_label,
        "model_name": args.model_name,
        "model_version": args.model_version,
        "harness_commit": args.harness_commit,
    }
    result = run_evaluation(
        test_path=args.test_path,
        split_manifest_path=split_manifest,
        predictions_path=args.predictions,
        run_metadata=run_metadata,
    )
    paths = write_evaluation_result(result, args.output_dir)
    metrics = result.summary["automatic_metrics"]
    format_metrics = metrics["format"]
    severity_metrics = metrics["severity"]
    print("IntegrAI model evaluation: COMPLETED")
    print(
        f"Test examples: {format_metrics['total_test_examples']} | "
        f"JSON parse valid: {format_metrics['json_parse_valid']} | "
        f"schema valid: {format_metrics['schema_valid']} | "
        f"severity accuracy (schema-valid): {severity_metrics['accuracy_on_schema_valid']}"
    )
    print(f"Summary: {paths['summary_markdown']}")
    print(f"Failure report: {paths['failure_report']}")
    print(f"Human review checklist: {paths['human_review_checklist']}")
    return 0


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
    if args.command == "evaluate":
        try:
            return _run_evaluate(args)
        except (OSError, ValueError, RuntimeError) as error:
            print(f"integrai-ml: error: {error}", file=sys.stderr)
            return 1
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
