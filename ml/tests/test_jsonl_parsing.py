"""Tests for JSONL parsing and explicit record routing."""

from __future__ import annotations

import json

from integrai_ml.cleaning import prepare_dataset
from tests.helpers import completion_text, make_source_line, make_triage_payload, make_valid_line


def _raw_bytes(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_valid_records_are_parsed_and_triage_examples_are_clean() -> None:
    raw = _raw_bytes(
        make_valid_line("First incident prompt about a synthetic router."),
        make_valid_line("Second incident prompt about a synthetic switch.", fenced=True),
    )
    dataset = prepare_dataset(raw)

    assert dataset.counts == {
        "source_records": 2,
        "validated_triage": 2,
        "unrelated_policy": 0,
        "quarantined": 0,
        "validation_failed": 0,
    }
    assert len(dataset.triage_examples) == 2
    for example in dataset.triage_examples:
        assert set(example) == {"enhanced_prompt", "enhanced_completion"}
        assert isinstance(example["enhanced_prompt"], str)
        assert isinstance(example["enhanced_completion"], str)

    manifest_modes = [record["parse_mode"] for record in dataset.manifest_records]
    assert manifest_modes == ["raw_json", "fenced_json"]
    assert dataset.manifest_records[1]["fence_removed"] is True


def test_invalid_jsonl_and_source_fields_are_quarantined_with_reasons() -> None:
    raw = _raw_bytes(
        make_valid_line("Valid incident prompt with enough unique words alpha beta gamma."),
        "{not valid json",
        "[]",
        '{"enhanced_prompt": "Only a prompt"}',
        '{"enhanced_prompt": "   ", "enhanced_completion": "{}"}',
        '{"enhanced_prompt": 123, "enhanced_completion": "{}"}',
    )
    dataset = prepare_dataset(raw)

    assert dataset.counts["source_records"] == 6
    assert dataset.counts["validated_triage"] == 1
    assert dataset.counts["quarantined"] == 5
    assert dataset.counts["validation_failed"] == 0
    assert dataset.counts["unrelated_policy"] == 0

    expected_codes = [
        "invalid_jsonl_line",
        "jsonl_record_not_object",
        "missing_required_source_field",
        "empty_required_source_field",
        "invalid_source_field_type",
    ]
    assert [entry["reason_code"] for entry in dataset.quarantined_entries] == expected_codes
    for entry in dataset.quarantined_entries:
        assert entry["reason"]
        assert entry["source_record_number"] >= 2
    quarantined_manifest = [
        record for record in dataset.manifest_records if record["disposition"] == "quarantined"
    ]
    assert len(quarantined_manifest) == 5
    for record in quarantined_manifest:
        assert record["reason_code"] in expected_codes
        assert record["reason"]
        assert record["requires_manual_review"] is True


def test_blank_jsonl_line_is_quarantined_not_silently_dropped() -> None:
    raw = _raw_bytes(
        make_valid_line("First valid prompt with unique words one two three four."),
        "",
        make_valid_line("Second valid prompt with unique words five six seven eight."),
    )
    dataset = prepare_dataset(raw)

    assert dataset.counts["source_records"] == 3
    assert dataset.counts["validated_triage"] == 2
    assert dataset.counts["quarantined"] == 1
    entry = dataset.quarantined_entries[0]
    assert entry["source_record_number"] == 2
    assert entry["reason_code"] == "empty_jsonl_line"
    assert entry["reason"]


def test_source_traceability_is_in_manifest_not_examples() -> None:
    raw = _raw_bytes(make_valid_line("Traceability prompt for the manifest only."))
    dataset = prepare_dataset(raw)

    example = dataset.triage_examples[0]
    assert set(example) == {"enhanced_prompt", "enhanced_completion"}
    manifest = dataset.manifest_records[0]
    assert manifest["source_record_number"] == 1
    assert isinstance(manifest["record_sha256"], str)
    assert isinstance(manifest["raw_prompt_sha256"], str)
    assert isinstance(manifest["raw_completion_sha256"], str)
    assert isinstance(manifest["cleaned_prompt_sha256"], str)
    assert isinstance(manifest["cleaned_completion_sha256"], str)


def test_top_level_extra_source_field_is_preserved_in_example() -> None:
    payload = make_triage_payload()
    line = make_source_line(
        "Prompt with an extra top-level source field.",
        completion_text(payload),
    )
    record = json.loads(line)
    record["source_metadata"] = {"origin": "synthetic"}
    raw = _raw_bytes(json.dumps(record, ensure_ascii=False))
    dataset = prepare_dataset(raw)

    assert dataset.counts["validated_triage"] == 1
    example = dataset.triage_examples[0]
    assert example["source_metadata"] == {"origin": "synthetic"}
    assert set(example) == {"enhanced_prompt", "enhanced_completion", "source_metadata"}
