"""Tests that duplicate and near-duplicate prompts cannot leak across splits."""

from __future__ import annotations

import json
from pathlib import Path

from integrai_ml.pipeline import run_pipeline
from integrai_ml.splitting import SPLITS
from tests.helpers import make_valid_line, unique_prompt, write_raw_lines


def _leakage_fixture_lines() -> list[str]:
    severities = ("LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN")
    lines: list[str] = []
    for index in range(24):
        lines.append(
            make_valid_line(
                unique_prompt(index, tokens=10),
                payload_overrides={"severity": severities[index % len(severities)]},
            )
        )

    # Exact duplicate prompt group: two extra records share unique_prompt(0).
    for _ in range(2):
        lines.append(
            make_valid_line(
                unique_prompt(0, tokens=10),
                payload_overrides={"severity": "HIGH"},
            )
        )

    # Near-duplicate prompt group: 60-token prompt with one changed token (Jaccard >= 0.80).
    tokens = [f"longtoken{index}" for index in range(60)]
    base = " ".join(tokens)
    variant = " ".join(
        "changedtoken" if index == 10 else token for index, token in enumerate(tokens)
    )
    lines.append(make_valid_line(base, payload_overrides={"severity": "MEDIUM"}))
    lines.append(make_valid_line(variant, payload_overrides={"severity": "HIGH"}))
    return lines


def test_duplicate_and_near_duplicate_clusters_cannot_cross_splits(tmp_path: Path) -> None:
    raw_path = tmp_path / "raw" / "incident.jsonl"
    processed_dir = tmp_path / "processed"
    splits_dir = tmp_path / "splits"
    reports_dir = tmp_path / "reports"
    write_raw_lines(raw_path, _leakage_fixture_lines())

    result = run_pipeline(
        raw_path=raw_path,
        processed_dir=processed_dir,
        splits_dir=splits_dir,
        reports_dir=reports_dir,
        seed=42,
    )

    manifest = json.loads((splits_dir / "split_manifest.json").read_text(encoding="utf-8"))
    records = manifest["records"]
    assert len(records) == 28
    assert manifest["counts"]["total_split_records"] == 28
    assert result.leakage_free is True

    by_cluster: dict[str, list[dict[str, object]]] = {}
    for record in records:
        by_cluster.setdefault(str(record["cluster_id"]), []).append(record)

    multi_clusters = [cluster for cluster in by_cluster.values() if len(cluster) > 1]
    assert sorted(len(cluster) for cluster in multi_clusters) == [2, 3]
    for cluster in multi_clusters:
        assert len({str(record["split"]) for record in cluster}) == 1

    leakage = manifest["leakage_checks"]
    assert leakage == {
        "prompt_clusters_crossing_splits": 0,
        "exact_duplicate_prompt_pairs_crossing_splits": 0,
        "near_duplicate_prompt_pairs_crossing_splits": 0,
        "shared_prompt_hashes_across_splits": 0,
        "shared_example_hashes_across_splits": 0,
        "leakage_free": True,
    }
    # Completion overlap is tracked as a diagnostic and does not make prompt leakage true.
    assert isinstance(
        manifest["completion_overlap_diagnostic"]["shared_completion_hashes_across_splits"], int
    )
    assert manifest["near_duplicate"]["multi_record_cluster_count"] == 2
    assert manifest["near_duplicate"]["exact_token_duplicate_pair_count"] == 2

    # Independently verify prompt hashes do not overlap across the written split files.
    prompts_by_split: dict[str, set[str]] = {}
    for split in SPLITS:
        prompts_by_split[split] = {
            json.loads(line)["enhanced_prompt"]
            for line in (splits_dir / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
        }
    for left_index, left in enumerate(SPLITS):
        for right in SPLITS[left_index + 1 :]:
            assert prompts_by_split[left].isdisjoint(prompts_by_split[right])

    # Leakage report mirrors the manifest and confirms zero crossings.
    report = json.loads((reports_dir / "split_report.json").read_text(encoding="utf-8"))
    assert report["leakage_checks"]["leakage_free"] is True
    assert report["counts"]["total_split_records"] == 28
