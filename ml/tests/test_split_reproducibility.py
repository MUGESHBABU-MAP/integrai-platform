"""Tests for deterministic, rerunnable splitting and output writing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from integrai_ml.cleaning import prepare_dataset
from integrai_ml.parsing import jsonl_bytes
from integrai_ml.pipeline import run_pipeline
from integrai_ml.splitting import SPLITS, build_splits
from tests.helpers import make_valid_line, snapshot_files, unique_prompt, write_raw_lines


def _synthetic_lines(count: int = 60) -> list[str]:
    severities = ("LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN")
    return [
        make_valid_line(
            unique_prompt(index, tokens=10),
            payload_overrides={"severity": severities[index % len(severities)]},
        )
        for index in range(count)
    ]


def test_build_splits_is_deterministic_for_a_fixed_seed() -> None:
    raw = ("\n".join(_synthetic_lines()) + "\n").encode("utf-8")
    dataset = prepare_dataset(raw)

    first = build_splits(dataset.triage_records, seed=42)
    second = build_splits(dataset.triage_records, seed=42)

    for split in SPLITS:
        assert first.split_examples[split] == second.split_examples[split]
        assert jsonl_bytes(first.split_examples[split]) == jsonl_bytes(second.split_examples[split])
    assert first.manifest == second.manifest
    assert first.split_by_source_line == second.split_by_source_line
    assert first.cluster_by_source_line == second.cluster_by_source_line
    assert first.leakage_summary == second.leakage_summary
    assert sum(first.manifest["counts"]["by_split"].values()) == 60
    assert first.manifest["seed"] == 42
    assert first.leakage_summary["leakage_free"] is True


def test_negative_seed_is_rejected() -> None:
    raw = ("\n".join(_synthetic_lines(5)) + "\n").encode("utf-8")
    dataset = prepare_dataset(raw)

    with pytest.raises(ValueError, match="non-negative"):
        build_splits(dataset.triage_records, seed=-1)


def test_pipeline_is_safely_rerunnable_and_byte_identical(tmp_path: Path) -> None:
    raw_path = tmp_path / "raw" / "incident_triage_instructions.jsonl"
    processed_dir = tmp_path / "processed"
    splits_dir = tmp_path / "splits"
    reports_dir = tmp_path / "reports"
    write_raw_lines(raw_path, _synthetic_lines())
    raw_before = raw_path.read_bytes()

    first_result = run_pipeline(
        raw_path=raw_path,
        processed_dir=processed_dir,
        splits_dir=splits_dir,
        reports_dir=reports_dir,
        seed=42,
    )
    first_processed = snapshot_files(processed_dir)
    first_splits = snapshot_files(splits_dir)
    first_reports = snapshot_files(reports_dir)

    second_result = run_pipeline(
        raw_path=raw_path,
        processed_dir=processed_dir,
        splits_dir=splits_dir,
        reports_dir=reports_dir,
        seed=42,
    )

    assert raw_path.read_bytes() == raw_before
    assert first_result.raw_sha256_before == first_result.raw_sha256_after
    assert second_result.raw_sha256_before == first_result.raw_sha256_after
    assert first_result.raw_hash_unchanged is True
    assert second_result.raw_hash_unchanged is True
    assert first_result.counts == second_result.counts
    assert first_result.split_counts == second_result.split_counts
    assert snapshot_files(processed_dir) == first_processed
    assert snapshot_files(splits_dir) == first_splits
    assert snapshot_files(reports_dir) == first_reports
    assert first_result.leakage_free is True


def test_pipeline_keeps_examples_free_of_audit_metadata(tmp_path: Path) -> None:
    raw_path = tmp_path / "raw" / "incident.jsonl"
    processed_dir = tmp_path / "processed"
    splits_dir = tmp_path / "splits"
    reports_dir = tmp_path / "reports"
    write_raw_lines(raw_path, _synthetic_lines(30))
    run_pipeline(
        raw_path=raw_path,
        processed_dir=processed_dir,
        splits_dir=splits_dir,
        reports_dir=reports_dir,
    )

    for path in [processed_dir / "triage_validated.jsonl"] + [
        splits_dir / f"{split}.jsonl" for split in SPLITS
    ]:
        for line in path.read_text(encoding="utf-8").splitlines():
            example = json.loads(line)
            assert set(example) == {"enhanced_prompt", "enhanced_completion"}

    cleaning_manifest = json.loads(
        (processed_dir / "cleaning_manifest.json").read_text(encoding="utf-8")
    )
    split_manifest = json.loads((splits_dir / "split_manifest.json").read_text(encoding="utf-8"))
    assert cleaning_manifest["records"][0]["source_record_number"] == 1
    assert "record_sha256" in cleaning_manifest["records"][0]
    assert split_manifest["records"][0]["source_record_number"] == 1
    assert "example_sha256" in split_manifest["records"][0]
    assert split_manifest["seed"] == 42


def test_pipeline_refuses_to_use_raw_directory_as_an_output_directory(tmp_path: Path) -> None:
    raw_path = tmp_path / "raw" / "incident.jsonl"
    write_raw_lines(raw_path, _synthetic_lines(5))

    with pytest.raises(ValueError, match="raw dataset directory"):
        run_pipeline(
            raw_path=raw_path,
            processed_dir=raw_path.parent,
            splits_dir=tmp_path / "splits",
            reports_dir=tmp_path / "reports",
        )
