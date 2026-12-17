"""Tests for malformed, unrelated and schema-invalid record handling."""

from __future__ import annotations

import json

from integrai_ml.cleaning import prepare_dataset
from tests.helpers import (
    completion_text,
    make_policy_payload,
    make_source_line,
    make_triage_payload,
    make_valid_line,
)


def _raw_bytes(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_invalid_records_are_routed_with_explicit_reasons_and_no_silent_loss() -> None:
    extra_valid_payload = make_triage_payload(
        severity="UNKNOWN",
        incident_category="infrastructure",
        packet_capture_filters=["eapol"],
    )
    missing_field_payload = make_triage_payload()
    del missing_field_payload["summary"]

    lines = [
        make_source_line(
            "Synthetic incident prompt alpha with an extra field and unknown severity.",
            completion_text(extra_valid_payload),
        ),
        make_valid_line("Synthetic incident prompt beta about a routine replacement."),
        make_source_line(
            "Synthetic malformed completion gamma.",
            '{"incident_category": "x", "severity": }',
        ),
        make_source_line(
            "Synthetic fenced malformed completion delta.",
            '```json\n{"incident_category": "x", }\n```',
        ),
        make_source_line(
            "Synthetic policy guardrail prompt epsilon.",
            completion_text(make_policy_payload()),
        ),
        make_valid_line(
            "Synthetic bad-severity prompt zeta.",
            payload_overrides={"severity": "SEVERE"},
        ),
        make_source_line(
            "Synthetic missing-field prompt eta.",
            completion_text(missing_field_payload),
        ),
        make_source_line(
            "Synthetic unknown-schema prompt theta.",
            json.dumps({"unexpected": "schema"}),
        ),
    ]
    dataset = prepare_dataset(_raw_bytes(*lines))

    assert dataset.counts == {
        "source_records": 8,
        "validated_triage": 2,
        "unrelated_policy": 1,
        "quarantined": 2,
        "validation_failed": 3,
    }
    assert (
        dataset.counts["validated_triage"]
        + dataset.counts["unrelated_policy"]
        + dataset.counts["quarantined"]
        + dataset.counts["validation_failed"]
        == dataset.counts["source_records"]
    )

    # Every manifest entry has a disposition, and every non-validated one has an explicit reason.
    for record in dataset.manifest_records:
        assert record["disposition"] in {
            "validated_triage",
            "unrelated_policy",
            "quarantined",
            "validation_failed",
        }
        if record["disposition"] != "validated_triage":
            assert record["reason_code"]
            assert isinstance(record["reason"], str) and record["reason"]

    # The two malformed completions are quarantined with explicit reasons and originals retained.
    assert [entry["source_record_number"] for entry in dataset.quarantined_entries] == [3, 4]
    for entry in dataset.quarantined_entries:
        assert entry["reason_code"] == "malformed_json_completion"
        assert "not attempted" in entry["reason"]
        assert isinstance(entry["enhanced_completion"], str)
        assert entry["enhanced_completion"]
    assert "Markdown JSON fence" in dataset.quarantined_entries[1]["reason"]
    assert "Automatic repair was not attempted" in dataset.quarantined_entries[0]["reason"]

    # The policy record is separate and was not forced into the triage schema.
    assert len(dataset.unrelated_policy_examples) == 1
    policy_example = dataset.unrelated_policy_examples[0]
    assert set(policy_example) == {"enhanced_prompt", "enhanced_completion"}
    policy_payload = json.loads(policy_example["enhanced_completion"])
    assert policy_payload["verdict"] == "ALLOW"
    assert "incident_category" not in policy_payload

    # Schema/missing-field/unrecognized-schema records are explicit validation failures.
    assert [entry["reason_code"] for entry in dataset.validation_failure_entries] == [
        "schema_validation_failed",
        "missing_target_fields",
        "unrelated_or_unrecognized_schema",
    ]
    assert [entry["source_record_number"] for entry in dataset.validation_failure_entries] == [
        6,
        7,
        8,
    ]

    # Validated examples keep extra fields, UNKNOWN severity and raw category, with no metadata.
    validated_manifest = [
        record for record in dataset.manifest_records if record["disposition"] == "validated_triage"
    ]
    assert [record["source_record_number"] for record in validated_manifest] == [1, 2]
    first_manifest = validated_manifest[0]
    assert first_manifest["extra_top_level_fields"] == ["packet_capture_filters"]
    assert first_manifest["review_flags"] == ["extra_top_level_fields", "unknown_severity"]
    assert first_manifest["requires_manual_review"] is True
    assert validated_manifest[1]["review_flags"] == []
    assert validated_manifest[1]["requires_manual_review"] is False

    validated_completion = json.loads(dataset.triage_examples[0]["enhanced_completion"])
    assert validated_completion["packet_capture_filters"] == ["eapol"]
    assert validated_completion["severity"] == "UNKNOWN"
    assert validated_completion["incident_category"] == "infrastructure"
    assert set(dataset.triage_examples[0]) == {"enhanced_prompt", "enhanced_completion"}
    assert set(dataset.triage_examples[1]) == {"enhanced_prompt", "enhanced_completion"}

    # Unrelated policy flag is recorded in the manifest but not in validated review flags.
    policy_manifest = [
        record for record in dataset.manifest_records if record["disposition"] == "unrelated_policy"
    ]
    assert len(policy_manifest) == 1
    assert policy_manifest[0]["source_record_number"] == 5
    assert policy_manifest[0]["reason_code"] == "unrelated_policy_schema"
