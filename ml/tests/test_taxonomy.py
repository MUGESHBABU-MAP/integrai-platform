"""Tests for report-only category taxonomy proposals."""

from __future__ import annotations

import json

from integrai_ml.cleaning import prepare_dataset
from integrai_ml.taxonomy import analyze_categories, propose_category_mapping
from tests.helpers import completion_text, make_source_line, make_triage_payload


def test_category_analysis_counts_and_proposal_are_deterministic() -> None:
    categories = [
        "infrastructure",
        "Performance Degradation",
        "infrastructure",
        "Network Connectivity / Firmware Regression",
        "Completely Novel Category XYZ",
    ]

    analysis = analyze_categories(categories)
    repeated = analyze_categories(categories)

    assert analysis == repeated
    assert analysis["record_count"] == 5
    assert analysis["distinct_category_count"] == 4
    assert analysis["singleton_category_count"] == 3
    assert analysis["singleton_record_count"] == 3
    assert analysis["repeated_category_count"] == 1
    assert analysis["repeated_record_count"] == 2
    assert analysis["top_categories"][0]["raw_category"] == "infrastructure"
    assert analysis["top_categories"][0]["count"] == 2
    assert analysis["naming_traits"]["contains_slash"]["record_count"] == 1
    assert analysis["naming_traits"]["all_lowercase"]["record_count"] == 2

    proposal = analysis["taxonomy_proposal"]
    assert proposal["status"] == "proposal_only_no_automatic_relabelling"
    mapping_by_raw = {entry["raw_category"]: entry for entry in proposal["mapping"]}
    assert mapping_by_raw["infrastructure"]["proposed_category"] == "Platform & Infrastructure"
    assert mapping_by_raw["infrastructure"]["requires_manual_review"] is False
    ambiguous = mapping_by_raw["Network Connectivity / Firmware Regression"]
    assert ambiguous["mapping_confidence"] == "composite_ambiguous"
    assert ambiguous["requires_manual_review"] is True
    assert ambiguous["matched_domains"] == ["Hardware & Firmware", "Network & Connectivity"]
    unclassified = mapping_by_raw["Completely Novel Category XYZ"]
    assert unclassified["mapping_confidence"] == "unclassified"
    assert unclassified["requires_manual_review"] is True
    assert proposal["mapping_status"]["record_counts"] == {
        "single_domain": 3,
        "composite_ambiguous": 1,
        "unclassified": 1,
    }


def test_taxonomy_proposal_does_not_change_record_labels() -> None:
    payload = make_triage_payload(incident_category="data_store")
    raw = (
        make_source_line(
            "Prompt with a raw category label that must not be rewritten.",
            completion_text(payload),
        )
        + "\n"
    ).encode("utf-8")

    dataset = prepare_dataset(raw)

    assert dataset.counts["validated_triage"] == 1
    cleaned_completion = json.loads(dataset.triage_examples[0]["enhanced_completion"])
    assert cleaned_completion["incident_category"] == "data_store"
    proposal = propose_category_mapping("data_store")
    assert proposal["proposed_category"] == "Database & Data Store"
    assert proposal["raw_category"] == "data_store"
