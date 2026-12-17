"""Pipeline orchestration, deterministic output writing and raw-file verification."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from integrai_ml import __version__
from integrai_ml.cleaning import PreparedDataset, prepare_dataset
from integrai_ml.parsing import jsonl_bytes
from integrai_ml.reporting import (
    PROCESSED_FILES,
    SPLIT_FILES,
    build_report_files,
)
from integrai_ml.splitting import DEFAULT_SEED, SPLITS, SplitResult, build_splits

DEFAULT_RAW_PATH = Path("data/raw/incident_triage_instructions.jsonl")
DEFAULT_PROCESSED_DIR = Path("data/processed")
DEFAULT_SPLITS_DIR = Path("data/splits")
DEFAULT_REPORTS_DIR = Path("reports/dataset")

REPORT_FILENAMES: tuple[str, ...] = (
    "audit_report.json",
    "audit_report.md",
    "schema_report.json",
    "schema_report.md",
    "category_analysis.json",
    "category_analysis.md",
    "category_taxonomy_mapping.csv",
    "severity_analysis.json",
    "severity_analysis.md",
    "split_report.json",
    "split_report.md",
)


@dataclass(frozen=True)
class PipelineResult:
    """Summary returned after a completed pipeline run."""

    counts: dict[str, int]
    split_counts: dict[str, int]
    seed: int
    raw_sha256_before: str
    raw_sha256_after: str
    raw_hash_unchanged: bool
    processed_dir: Path
    splits_dir: Path
    reports_dir: Path
    leakage_free: bool


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(file_descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        Path(temp_name).replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            Path(temp_name).unlink()
        raise


def _validate_paths(
    raw_path: Path,
    processed_dir: Path,
    splits_dir: Path,
    reports_dir: Path,
) -> None:
    raw_resolved = raw_path.resolve()
    directories = {
        "processed_dir": processed_dir.resolve(),
        "splits_dir": splits_dir.resolve(),
        "reports_dir": reports_dir.resolve(),
    }
    if len(set(directories.values())) != len(directories):
        raise ValueError("processed_dir, splits_dir and reports_dir must be distinct directories")
    if raw_resolved.parent in directories.values():
        raise ValueError("Output directories must not be the raw dataset directory")
    expected_files = {
        **{name: processed_dir.resolve() / name for name in PROCESSED_FILES},
        **{name: processed_dir.resolve() / "cleaning_manifest.json" for name in ["manifest"]},
        **{name: splits_dir.resolve() / name for name in SPLIT_FILES},
        **{name: splits_dir.resolve() / "split_manifest.json" for name in ["manifest"]},
    }
    if raw_resolved in expected_files.values():
        raise ValueError("Refusing to overwrite the raw dataset with a generated output file")


def _file_hashes(files: dict[str, bytes]) -> dict[str, str]:
    return {name: _sha256_bytes(data) for name, data in sorted(files.items())}


def _build_cleaning_manifest(
    dataset: PreparedDataset,
    *,
    raw_sha256_after: str,
    raw_hash_unchanged: bool,
    processed_hashes: dict[str, str],
) -> dict[str, Any]:
    return {
        "manifest_version": 1,
        "pipeline": "integrai-ml",
        "pipeline_version": __version__,
        "source": {
            "path": "data/raw/incident_triage_instructions.jsonl",
            "sha256_before": dataset.raw_sha256,
            "sha256_after": raw_sha256_after,
            "hash_unchanged": raw_hash_unchanged,
            "size_bytes": dataset.raw_size_bytes,
            "line_count": dataset.raw_line_count,
        },
        "counts": dataset.counts,
        "review_flag_counts": dataset.review_flag_counts,
        "duplicate_summary": dataset.duplicate_summary,
        "output_files_sha256": processed_hashes,
        "metadata_note": (
            "Source line numbers, hashes, parse metadata, flags and rejection reasons are kept in "
            "this manifest; model example JSONL files contain only prompt/completion data fields."
        ),
        "records": dataset.manifest_records,
    }


def _build_split_manifest(
    dataset: PreparedDataset,
    split_result: SplitResult,
    split_hashes: dict[str, str],
) -> dict[str, Any]:
    manifest = dict(split_result.manifest)
    manifest["pipeline"] = "integrai-ml"
    manifest["pipeline_version"] = __version__
    manifest["source_sha256"] = dataset.raw_sha256
    manifest["output_files_sha256"] = split_hashes
    return manifest


def _verify_raw_hash(raw_path: Path, expected: str, stage: str) -> str:
    actual = _sha256_file(raw_path)
    if actual != expected:
        raise RuntimeError(
            f"Raw dataset hash changed during {stage}: expected {expected}, found {actual}. "
            "Aborting without completing output generation."
        )
    return actual


def run_pipeline(
    *,
    raw_path: Path = DEFAULT_RAW_PATH,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    splits_dir: Path = DEFAULT_SPLITS_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    seed: int = DEFAULT_SEED,
) -> PipelineResult:
    """Run the complete deterministic dataset preparation pipeline."""

    _validate_paths(raw_path, processed_dir, splits_dir, reports_dir)
    raw_bytes = raw_path.read_bytes()
    raw_sha256_before = _sha256_bytes(raw_bytes)

    dataset = prepare_dataset(raw_bytes)
    if dataset.raw_sha256 != raw_sha256_before:
        raise RuntimeError("Internal hash mismatch after reading the raw dataset")

    split_result = build_splits(dataset.triage_records, seed=seed)

    processed_files: dict[str, bytes] = {
        "triage_validated.jsonl": jsonl_bytes(dataset.triage_examples),
        "quarantined_malformed.jsonl": jsonl_bytes(dataset.quarantined_entries),
        "unrelated_policy.jsonl": jsonl_bytes(dataset.unrelated_policy_examples),
        "validation_failures.jsonl": jsonl_bytes(dataset.validation_failure_entries),
    }
    split_files: dict[str, bytes] = {
        f"{split}.jsonl": jsonl_bytes(split_result.split_examples[split]) for split in SPLITS
    }
    processed_hashes = _file_hashes(processed_files)
    split_hashes = _file_hashes(split_files)

    raw_sha256_after = _verify_raw_hash(raw_path, raw_sha256_before, "pre-write verification")

    for name, data in processed_files.items():
        _atomic_write_bytes(processed_dir / name, data)
    for name, data in split_files.items():
        _atomic_write_bytes(splits_dir / name, data)

    raw_sha256_after = _verify_raw_hash(raw_path, raw_sha256_before, "data output writes")

    cleaning_manifest = _build_cleaning_manifest(
        dataset,
        raw_sha256_after=raw_sha256_after,
        raw_hash_unchanged=raw_sha256_after == raw_sha256_before,
        processed_hashes={
            f"data/processed/{name}": digest for name, digest in processed_hashes.items()
        },
    )
    split_manifest = _build_split_manifest(
        dataset,
        split_result,
        {f"data/splits/{name}": digest for name, digest in split_hashes.items()},
    )
    _atomic_write_bytes(processed_dir / "cleaning_manifest.json", _json_bytes(cleaning_manifest))
    _atomic_write_bytes(splits_dir / "split_manifest.json", _json_bytes(split_manifest))

    raw_sha256_after = _verify_raw_hash(raw_path, raw_sha256_before, "manifest writes")

    combined_hashes = {**processed_hashes, **split_hashes}
    report_files_text = build_report_files(
        dataset,
        split_result,
        raw_sha256_after=raw_sha256_after,
        raw_hash_unchanged=raw_sha256_after == raw_sha256_before,
        data_file_hashes=combined_hashes,
    )
    for name in REPORT_FILENAMES:
        _atomic_write_bytes(reports_dir / name, report_files_text[name].encode("utf-8"))

    raw_sha256_after = _verify_raw_hash(raw_path, raw_sha256_before, "final verification")

    return PipelineResult(
        counts=dataset.counts,
        split_counts={split: len(split_result.split_examples[split]) for split in SPLITS},
        seed=seed,
        raw_sha256_before=raw_sha256_before,
        raw_sha256_after=raw_sha256_after,
        raw_hash_unchanged=raw_sha256_after == raw_sha256_before,
        processed_dir=processed_dir,
        splits_dir=splits_dir,
        reports_dir=reports_dir,
        leakage_free=bool(split_result.leakage_summary["leakage_free"]),
    )
