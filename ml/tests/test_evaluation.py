"""Tests for the deterministic held-out evaluation harness.

All fixtures here are synthetic temporary test data. They verify metric arithmetic and
report plumbing only; no synthetic prediction file is written into the repository or
reported as an evaluation result.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from integrai_ml.cli import main
from integrai_ml.evaluation import (
    EvaluationInputError,
    EvaluationResult,
    PredictionSet,
    build_pending_evaluation,
    evaluate_predictions,
    load_predictions,
    load_test_examples,
    run_evaluation,
)
from integrai_ml.evaluation_reporting import (
    HUMAN_REVIEW_MANUAL_COLUMNS,
    write_evaluation_result,
    write_pending_evaluation,
)
from integrai_ml.parsing import serialize_jsonl_record
from tests.helpers import completion_text, make_triage_payload


@dataclass(frozen=True)
class SplitFixture:
    test_path: Path
    manifest_path: Path
    prompts: list[str]
    completions: list[str]
    payloads: list[dict[str, Any]]


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _payload(**overrides: Any) -> dict[str, Any]:
    return make_triage_payload(**overrides)


def _write_fixture(
    tmp_path: Path,
    payloads: list[dict[str, Any]],
    prompts: list[str],
    *,
    name: str = "fixture",
) -> SplitFixture:
    assert len(payloads) == len(prompts)
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    test_path = root / "test.jsonl"
    manifest_path = root / "split_manifest.json"

    lines: list[str] = []
    completions: list[str] = []
    manifest_records: list[dict[str, Any]] = []
    for index, (payload, prompt) in enumerate(zip(payloads, prompts, strict=True), start=1):
        completion = completion_text(payload)
        record = {"enhanced_prompt": prompt, "enhanced_completion": completion}
        line = serialize_jsonl_record(record)
        lines.append(line)
        completions.append(completion)
        manifest_records.append(
            {
                "source_record_number": index + 100,
                "cluster_id": f"cluster-{index:04d}",
                "split": "test",
                "prompt_sha256": _sha256_text(prompt),
                "completion_sha256": _sha256_text(completion),
                "example_sha256": _sha256_text(line),
            }
        )
    test_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    test_path.write_bytes(test_bytes)
    manifest = {
        "manifest_version": 1,
        "seed": 42,
        "counts": {
            "total_split_records": len(payloads),
            "by_split": {"test": len(payloads), "train": 0, "validation": 0},
        },
        "leakage_checks": {"leakage_free": True},
        "output_files_sha256": {"data/splits/test.jsonl": _sha256_bytes(test_bytes)},
        "records": manifest_records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return SplitFixture(
        test_path=test_path,
        manifest_path=manifest_path,
        prompts=prompts,
        completions=completions,
        payloads=payloads,
    )


def _write_predictions(path: Path, rows: list[tuple[str, str]] | list[dict[str, Any]]) -> Path:
    lines: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            lines.append(json.dumps(row, ensure_ascii=False))
        else:
            example_id, prediction = row
            lines.append(
                json.dumps(
                    {"example_id": example_id, "prediction": prediction},
                    ensure_ascii=False,
                )
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _four_example_fixture(tmp_path: Path) -> SplitFixture:
    payloads = [
        _payload(
            incident_category="Network Connectivity",
            severity="HIGH",
            escalation_required=True,
        ),
        _payload(
            incident_category="Kafka broker consumer lag",
            severity="CRITICAL",
            escalation_required=True,
        ),
        _payload(
            incident_category="Database lock contention",
            severity="MEDIUM",
            escalation_required=False,
        ),
        _payload(
            incident_category="Network Connectivity / Firmware Regression",
            severity="LOW",
            escalation_required=True,
        ),
    ]
    prompts = [
        "Router edge-1 interface flapping with packet loss and BGP resets.",
        "Kafka broker order-events consumer lag rising with message processing errors.",
        "Database lock contention blocking invoice posting transactions.",
        "Network connectivity drops after firmware regression on branch gateway.",
    ]
    return _write_fixture(tmp_path, payloads, prompts)


def test_pending_evaluation_writes_no_metrics_and_no_prediction_artifacts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _write_fixture(
        tmp_path,
        [
            _payload(incident_category="Network Connectivity", severity="HIGH"),
            _payload(incident_category="Database lock contention", severity="MEDIUM"),
        ],
        ["Router prompt with unique words alpha beta.", "Database prompt with words gamma delta."],
    )
    before = fixture.test_path.read_bytes()
    output_dir = tmp_path / "evaluation"

    exit_code = main(
        [
            "evaluate",
            "--test-path",
            str(fixture.test_path),
            "--split-manifest",
            str(fixture.manifest_path),
            "--output-dir",
            str(output_dir),
        ]
    )

    assert exit_code == 0
    stdout = capsys.readouterr().out
    assert "PENDING" in stdout
    assert "no model metrics were computed" in stdout

    pending_json = json.loads((output_dir / "pending_evaluation.json").read_text())
    assert pending_json["status"] == "pending"
    assert pending_json["predictions_received"] == 0
    assert pending_json["automatic_metrics"] is None
    assert pending_json["dataset"]["test_examples"] == 2
    assert pending_json["dataset"]["split_manifest_verified"] is True
    assert pending_json["dataset"]["manifest_seed"] == 42
    assert pending_json["dataset"]["leakage_free"] is True
    assert "No model predictions were supplied" in pending_json["note"]

    pending_markdown = (output_dir / "pending_evaluation.md").read_text()
    assert "PENDING" in pending_markdown
    assert "Evaluation is pending." in pending_markdown
    assert "No predictions or" in pending_markdown
    assert not (output_dir / "summary.json").exists()
    assert not (output_dir / "human_review.csv").exists()
    assert fixture.test_path.read_bytes() == before


def test_pending_helpers_do_not_overwrite_completed_summary(tmp_path: Path) -> None:
    fixture = _four_example_fixture(tmp_path)
    examples, dataset_info = load_test_examples(fixture.test_path, fixture.manifest_path)
    pending = build_pending_evaluation(examples, dataset_info)
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    completed_marker = output_dir / "summary.json"
    completed_marker.write_text('{"keep": true}\n', encoding="utf-8")

    paths = write_pending_evaluation(pending, output_dir)

    assert paths["pending_json"].name == "pending_evaluation.json"
    assert paths["pending_markdown"].name == "pending_evaluation.md"
    assert completed_marker.read_text(encoding="utf-8") == '{"keep": true}\n'


def test_test_split_integrity_and_manifest_hash_errors(tmp_path: Path) -> None:
    fixture = _four_example_fixture(tmp_path)

    examples, dataset_info = load_test_examples(fixture.test_path, fixture.manifest_path)
    assert [example.example_id for example in examples] == [
        "test-0001",
        "test-0002",
        "test-0003",
        "test-0004",
    ]
    assert [example.source_record_number for example in examples] == [101, 102, 103, 104]
    assert dataset_info.test_examples == 4
    assert dataset_info.manifest_verified is True
    assert dataset_info.manifest_seed == 42
    assert dataset_info.leakage_free is True
    assert dataset_info.split_counts == {"test": 4, "train": 0, "validation": 0}

    original_manifest = json.loads(fixture.manifest_path.read_text())
    original_test = fixture.test_path.read_bytes()

    tampered_test = tmp_path / "tampered_test.jsonl"
    tampered_test.write_bytes(original_test.replace(b"Router edge-1", b"Router edge-2"))
    with pytest.raises(EvaluationInputError, match="SHA-256"):
        load_test_examples(tampered_test, fixture.manifest_path)

    bad_leakage = copy.deepcopy(original_manifest)
    bad_leakage["leakage_checks"]["leakage_free"] = False
    bad_leakage_path = tmp_path / "bad_leakage.json"
    bad_leakage_path.write_text(json.dumps(bad_leakage), encoding="utf-8")
    with pytest.raises(EvaluationInputError, match="leakage_free"):
        load_test_examples(fixture.test_path, bad_leakage_path)

    bad_record_hash = copy.deepcopy(original_manifest)
    bad_record_hash["records"][0]["prompt_sha256"] = "0" * 64
    bad_record_hash_path = tmp_path / "bad_record_hash.json"
    bad_record_hash_path.write_text(json.dumps(bad_record_hash), encoding="utf-8")
    with pytest.raises(EvaluationInputError, match="prompt hash"):
        load_test_examples(fixture.test_path, bad_record_hash_path)

    no_test_hash = copy.deepcopy(original_manifest)
    no_test_hash["output_files_sha256"] = {}
    no_test_hash_path = tmp_path / "no_test_hash.json"
    no_test_hash_path.write_text(json.dumps(no_test_hash), encoding="utf-8")
    with pytest.raises(EvaluationInputError, match="no test"):
        load_test_examples(fixture.test_path, no_test_hash_path)


def test_load_predictions_accepts_complete_file_and_rejects_invalid_inputs(
    tmp_path: Path,
) -> None:
    expected = ["test-0001", "test-0002"]
    valid_path = _write_predictions(
        tmp_path / "predictions.jsonl",
        [("test-0002", "  fenced output  "), ("test-0001", '{"valid": "json"}')],
    )
    prediction_set = load_predictions(valid_path, expected)
    assert prediction_set.predictions == {
        "test-0002": "  fenced output  ",
        "test-0001": '{"valid": "json"}',
    }
    assert len(prediction_set.sha256) == 64

    invalid_cases: list[tuple[str, str]] = [
        (
            "\n".join(
                [
                    '{"example_id": "test-0001", "prediction": "a"}',
                    '{"example_id": "test-0001", "prediction": "b"}',
                ]
            ),
            "duplicates example_id",
        ),
        (
            "\n".join(
                [
                    '{"example_id": "test-0001", "prediction": "a"}',
                    '{"example_id": "test-0002", "prediction": "b"}',
                    '{"example_id": "test-9999", "prediction": "c"}',
                ]
            ),
            "unknown example_id",
        ),
        ('{"example_id": "test-0001", "prediction": "a"}', "missing 1 test example"),
        ('{"example_id": "test-0001"}', "exactly the fields"),
        (
            '{"example_id": "test-0001", "prediction": "a", "extra": true}',
            "exactly the fields",
        ),
        ('{"example_id": "test-0001", "prediction": 123}', "prediction must be"),
        ("{not json", "not valid JSON"),
        ("", "blank"),
        ("[]", "must be a JSON object"),
    ]
    for index, (content, match) in enumerate(invalid_cases):
        path = tmp_path / f"invalid-{index}.jsonl"
        path.write_text(content + "\n", encoding="utf-8")
        with pytest.raises(EvaluationInputError, match=match):
            load_predictions(path, expected)


def test_automatic_metrics_reports_and_failure_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = _four_example_fixture(tmp_path)
    predictions_path = fixture.test_path.parent / "predictions.jsonl"

    variant = copy.deepcopy(fixture.payloads[1])
    variant["incident_category"] = "Message queue consumer lag"
    variant["severity"] = "HIGH"
    variant["escalation_required"] = False
    invalid_schema = copy.deepcopy(fixture.payloads[3])
    del invalid_schema["recommended_actions"]

    rows = [
        ("test-0001", fixture.completions[0]),
        ("test-0002", completion_text(variant, fenced=True)),
        ("test-0003", "Error: model refused to produce JSON."),
        ("test-0004", json.dumps(invalid_schema, ensure_ascii=False, indent=2)),
    ]
    _write_predictions(predictions_path, rows)
    test_before = fixture.test_path.read_bytes()
    predictions_before = predictions_path.read_bytes()

    run_metadata = {
        "run_label": "unit-test",
        "model_name": "unit-model",
        "model_version": "v0",
        "harness_commit": "test-commit",
    }
    result = run_evaluation(
        test_path=fixture.test_path,
        split_manifest_path=fixture.manifest_path,
        predictions_path=predictions_path,
        run_metadata=run_metadata,
    )
    summary = result.summary
    assert summary["status"] == "completed"
    assert summary["dataset"]["test_examples"] == 4
    assert summary["dataset"]["test_sha256"] == _sha256_bytes(test_before)
    assert summary["predictions"]["predictions_received"] == 4
    assert summary["predictions"]["predictions_sha256"] == _sha256_bytes(predictions_before)
    assert summary["predictions"]["run_metadata"] == run_metadata
    assert summary["predictions"]["example_id_scheme"].startswith("test-0001")

    metrics = summary["automatic_metrics"]
    fmt = metrics["format"]
    assert fmt["total_test_examples"] == 4
    assert fmt["json_parse_valid"] == 3
    assert fmt["json_parse_valid_rate"] == 0.75
    assert fmt["schema_valid"] == 2
    assert fmt["schema_valid_rate"] == 0.5
    assert fmt["schema_valid_given_json_parse_valid_rate"] == 0.666667
    assert fmt["parse_mode_counts"] == {"fenced_json": 1, "raw_json": 2}
    assert fmt["json_parse_error_counts"] == {"malformed_json_completion": 1}
    assert fmt["schema_error_field_counts"] == {"recommended_actions": 1}
    assert fmt["schema_error_type_counts"] == {"missing": 1}

    severity = metrics["severity"]
    assert severity["accuracy_on_schema_valid"] == 0.5
    assert severity["accuracy_all_examples_invalid_as_incorrect"] == 0.25
    assert severity["evaluable_predictions"] == 2
    assert severity["coverage_of_test_set"] == 0.5
    assert severity["ground_truth_distribution"] == {
        "LOW": 1,
        "MEDIUM": 1,
        "HIGH": 1,
        "CRITICAL": 1,
        "UNKNOWN": 0,
    }
    assert severity["predicted_distribution_on_schema_valid"]["HIGH"] == 2
    assert severity["per_class"]["HIGH"] == {
        "support_total": 1,
        "support_evaluated": 1,
        "predicted": 2,
        "true_positive": 1,
        "false_positive": 1,
        "false_negative": 0,
        "precision": 0.5,
        "recall": 1.0,
        "f1": 0.666667,
    }
    assert severity["per_class"]["CRITICAL"]["recall"] == 0.0
    assert severity["per_class"]["CRITICAL"]["f1"] == 0.0
    assert severity["per_class"]["LOW"]["support_evaluated"] == 0
    assert severity["per_class"]["LOW"]["f1"] is None
    assert severity["macro_f1_labels_with_support"] == 0.333333
    assert severity["confusion_matrix"]["matrix"][2][2] == 1  # HIGH -> HIGH
    assert severity["confusion_matrix"]["matrix"][3][2] == 1  # CRITICAL -> HIGH

    category = metrics["category"]
    assert category["raw_exact_match_on_schema_valid"] == 0.5
    assert category["raw_exact_match_all_examples_invalid_as_incorrect"] == 0.25
    assert category["proposed_domain_primary_exact_match_on_schema_valid"] == 1.0
    assert category["proposed_domain_overlap_on_schema_valid"] == 1.0
    assert category["fragmentation"] == {
        "distinct_ground_truth_raw_labels": 4,
        "distinct_ground_truth_normalized_labels": 4,
        "singleton_normalized_labels": 4,
        "normalization": (
            "exact label match after collapsing whitespace and casefolding; no synonym "
            "guessing or label rewriting"
        ),
    }
    domain_per_class = category["domain_metrics"]["per_class"]
    assert domain_per_class["Integration & Messaging"]["true_positive"] == 1
    assert domain_per_class["Network & Connectivity"]["true_positive"] == 1
    assert category["unclassified"]["ground_truth_total"] == 0

    escalation = metrics["escalation"]
    assert escalation["accuracy_on_schema_valid"] == 0.5
    assert escalation["accuracy_all_examples_invalid_as_incorrect"] == 0.25
    assert escalation["confusion_counts"] == {
        "true_positive": 1,
        "false_negative": 1,
        "false_positive": 0,
        "true_negative": 0,
    }
    assert escalation["ground_truth_distribution"] == {"true": 3, "false": 1}
    assert escalation["predicted_distribution_on_schema_valid"] == {"true": 1, "false": 1}

    root_causes = metrics["root_causes_and_evidence"]
    assert root_causes["predictions_with_root_causes_on_schema_valid"] == 2
    assert root_causes["presence_rate_all_examples_invalid_as_absent"] == 0.5
    assert root_causes["total_root_causes"] == 2
    assert root_causes["root_causes_with_non_blank_evidence"] == 2
    assert root_causes["root_causes_with_non_blank_evidence_rate"] == 1.0
    assert root_causes["confidence_distribution"] == {"HIGH": 2, "MEDIUM": 0, "LOW": 0}
    assert root_causes["ground_truth"]["total_root_causes"] == 4
    assert root_causes["ground_truth"]["average_root_causes_per_example"] == 1.0

    for field_name in (
        "diagnostic_steps",
        "recommended_actions",
        "missing_information",
        "uncertainty_notes",
    ):
        field_metrics = metrics[field_name]
        assert field_metrics["evaluable_predictions"] == 2
        assert field_metrics["presence_rate_on_schema_valid"] == 1.0
        assert field_metrics["presence_rate_all_examples_invalid_as_absent"] == 0.5
        assert field_metrics["total_items"] == 2
        assert field_metrics["ground_truth"]["total_items"] == 4

    summary_structure = metrics["summary_structure"]
    assert summary_structure["predictions_with_summary_on_schema_valid"] == 2
    assert summary_structure["quality_scored_automatically"] is False
    assert summary_structure["human_review_metric"] == "summary_quality"

    assert summary["failures"]["examples_with_any_failure"] == 3
    assert summary["failures"]["examples_without_any_failure"] == 1
    assert summary["failures"]["counts_by_reason"] == {
        "category_exact_label_mismatch": 1,
        "escalation_mismatch": 1,
        "json_parse_invalid": 1,
        "schema_invalid": 1,
        "severity_mismatch": 1,
    }

    examples = result.per_example
    assert [record["example_id"] for record in examples] == [
        "test-0001",
        "test-0002",
        "test-0003",
        "test-0004",
    ]
    assert [record["source_record_number"] for record in examples] == [101, 102, 103, 104]
    assert examples[0]["failure_reasons"] == []
    assert examples[0]["parse"]["parse_mode"] == "raw_json"
    assert examples[0]["schema"]["valid"] is True
    assert examples[0]["category"]["raw_exact_match"] is True
    assert examples[0]["category"]["domain_primary_exact_match"] is True
    assert examples[0]["severity"]["match"] is True
    assert examples[0]["escalation"]["match"] is True
    assert examples[0]["structure"]["diagnostic_steps_count"] == 1

    assert examples[1]["parse"]["parse_mode"] == "fenced_json"
    assert examples[1]["parse"]["fence_removed"] is True
    assert examples[1]["schema"]["valid"] is True
    assert examples[1]["category"]["raw_exact_match"] is False
    assert examples[1]["category"]["domain_primary_exact_match"] is True
    assert examples[1]["category"]["domain_overlap"] is True
    assert examples[1]["severity"]["match"] is False
    assert examples[1]["escalation"]["match"] is False
    assert examples[1]["failure_reasons"] == [
        "category_exact_label_mismatch",
        "severity_mismatch",
        "escalation_mismatch",
    ]

    assert examples[2]["parse"]["valid"] is False
    assert examples[2]["parse"]["error_code"] == "malformed_json_completion"
    assert examples[2]["schema"]["valid"] is False
    assert examples[2]["schema"]["errors"] == []
    assert examples[2]["predicted"] is None
    assert examples[2]["failure_reasons"] == ["json_parse_invalid"]

    assert examples[3]["parse"]["valid"] is True
    assert examples[3]["schema"]["valid"] is False
    assert examples[3]["schema"]["errors"][0]["loc"] == "recommended_actions"
    assert examples[3]["schema"]["errors"][0]["type"] == "missing"
    assert examples[3]["predicted"] is None
    assert examples[3]["failure_reasons"] == ["schema_invalid"]

    output_dir = tmp_path / "reports"
    paths = write_evaluation_result(result, output_dir)
    assert set(paths) == {
        "summary_json",
        "summary_markdown",
        "per_example_jsonl",
        "failures_csv",
        "failure_report",
        "human_review_checklist",
        "human_review_csv",
    }
    for path in paths.values():
        assert path.is_file()
    written_summary = json.loads(paths["summary_json"].read_text(encoding="utf-8"))
    assert written_summary["automatic_metrics"]["severity"]["accuracy_on_schema_valid"] == 0.5

    summary_markdown = paths["summary_markdown"].read_text(encoding="utf-8")
    assert "**Status:** COMPLETED" in summary_markdown
    assert "Qualitative metrics — human review required" in summary_markdown
    assert "Summary quality is not scored automatically" in summary_markdown
    assert "summary_quality" in summary_markdown

    with paths["failures_csv"].open(encoding="utf-8", newline="") as handle:
        failure_rows = list(csv.DictReader(handle))
    assert [row["example_id"] for row in failure_rows] == [
        "test-0002",
        "test-0003",
        "test-0004",
    ]
    assert failure_rows[0]["failure_reasons"] == (
        "category_exact_label_mismatch; severity_mismatch; escalation_mismatch"
    )
    assert failure_rows[1]["parse_error_code"] == "malformed_json_completion"
    assert failure_rows[2]["schema_errors"] == "recommended_actions: missing"

    failure_report = paths["failure_report"].read_text(encoding="utf-8")
    assert "| test-0002 |" in failure_report
    assert "| test-0003 |" in failure_report
    assert "| test-0004 |" in failure_report
    assert "| test-0001 |" not in failure_report

    per_example_lines = paths["per_example_jsonl"].read_text(encoding="utf-8").splitlines()
    assert len(per_example_lines) == 4
    assert [json.loads(line)["example_id"] for line in per_example_lines] == [
        "test-0001",
        "test-0002",
        "test-0003",
        "test-0004",
    ]

    with paths["human_review_csv"].open(encoding="utf-8", newline="") as handle:
        review_rows = list(csv.DictReader(handle))
    assert len(review_rows) == 4
    for row in review_rows:
        for column in HUMAN_REVIEW_MANUAL_COLUMNS:
            assert row[column] == ""
    assert review_rows[0]["prediction"] == fixture.completions[0]
    assert review_rows[0]["ground_truth_completion"] == fixture.completions[0]
    assert review_rows[1]["severity_ground_truth"] == "CRITICAL"
    assert review_rows[1]["severity_predicted"] == "HIGH"
    assert review_rows[2]["prediction"] == "Error: model refused to produce JSON."
    assert review_rows[2]["summary_predicted"] == ""
    assert review_rows[2]["root_causes_predicted"] == ""
    assert "severity_mismatch" in review_rows[1]["automatic_failure_reasons"]

    checklist = paths["human_review_checklist"].read_text(encoding="utf-8")
    assert "No human ratings have been entered" in checklist
    assert "unsafe_action_found" in checklist
    assert "at least two independent reviewers" in checklist

    second_output_dir = tmp_path / "reports-second"
    second_paths = write_evaluation_result(result, second_output_dir)
    for key, path in paths.items():
        assert path.read_bytes() == second_paths[key].read_bytes()

    assert fixture.test_path.read_bytes() == test_before
    assert predictions_path.read_bytes() == predictions_before

    cli_output_dir = tmp_path / "cli-reports"
    exit_code = main(
        [
            "evaluate",
            "--test-path",
            str(fixture.test_path),
            "--split-manifest",
            str(fixture.manifest_path),
            "--predictions",
            str(predictions_path),
            "--output-dir",
            str(cli_output_dir),
            "--run-label",
            "cli-test",
            "--model-name",
            "unit-model",
            "--model-version",
            "v0",
            "--harness-commit",
            "test-commit",
        ]
    )
    assert exit_code == 0
    stdout = capsys.readouterr().out
    assert "COMPLETED" in stdout
    assert "JSON parse valid: 3" in stdout
    assert "schema valid: 2" in stdout
    cli_summary = json.loads((cli_output_dir / "summary.json").read_text(encoding="utf-8"))
    assert cli_summary["predictions"]["run_metadata"]["run_label"] == "cli-test"
    assert cli_summary["predictions"]["run_metadata"]["model_name"] == "unit-model"
    assert (cli_output_dir / "human_review.csv").is_file()
    assert fixture.test_path.read_bytes() == test_before


def test_fragmented_category_labels_use_exact_and_provisional_domain_metrics(
    tmp_path: Path,
) -> None:
    payloads = [
        _payload(
            incident_category="Network Connectivity / Firmware Regression",
            severity="HIGH",
            escalation_required=True,
        ),
        _payload(
            incident_category="Kafka broker consumer lag",
            severity="HIGH",
            escalation_required=True,
        ),
    ]
    prompts = [
        "Branch gateway drops connections after a firmware upgrade.",
        "Kafka broker consumer lag grows while messages queue up.",
    ]
    fixture = _write_fixture(tmp_path, payloads, prompts, name="category")
    variant = copy.deepcopy(payloads[0])
    variant["incident_category"] = "Network Connectivity"
    predictions_path = _write_predictions(
        fixture.test_path.parent / "predictions.jsonl",
        [
            ("test-0001", completion_text(variant)),
            ("test-0002", fixture.completions[1]),
        ],
    )

    result = run_evaluation(
        test_path=fixture.test_path,
        split_manifest_path=fixture.manifest_path,
        predictions_path=predictions_path,
    )
    category = result.summary["automatic_metrics"]["category"]
    assert category["raw_exact_match_on_schema_valid"] == 0.5
    assert category["raw_exact_match_all_examples_invalid_as_incorrect"] == 0.5
    assert category["proposed_domain_primary_exact_match_on_schema_valid"] == 0.5
    assert category["proposed_domain_overlap_on_schema_valid"] == 1.0
    assert category["fragmentation"]["distinct_ground_truth_raw_labels"] == 2
    assert category["fragmentation"]["singleton_normalized_labels"] == 2

    first = result.per_example[0]
    assert first["category"]["ground_truth_proposed_domain"] == "Hardware & Firmware"
    assert first["category"]["ground_truth_matched_domains"] == [
        "Hardware & Firmware",
        "Network & Connectivity",
    ]
    assert first["category"]["ground_truth_mapping_confidence"] == "composite_ambiguous"
    assert first["category"]["predicted_proposed_domain"] == "Network & Connectivity"
    assert first["category"]["raw_exact_match"] is False
    assert first["category"]["domain_primary_exact_match"] is False
    assert first["category"]["domain_overlap"] is True
    assert first["failure_reasons"] == [
        "category_exact_label_mismatch",
        "category_domain_primary_mismatch",
    ]
    second = result.per_example[1]
    assert second["category"]["raw_exact_match"] is True
    assert second["category"]["domain_primary_exact_match"] is True
    assert second["failure_reasons"] == []
    assert result.summary["failures"]["counts_by_reason"] == {
        "category_domain_primary_mismatch": 1,
        "category_exact_label_mismatch": 1,
    }


def test_evaluate_predictions_rejects_incomplete_or_extra_mapping(tmp_path: Path) -> None:
    fixture = _four_example_fixture(tmp_path)
    examples, dataset_info = load_test_examples(fixture.test_path, fixture.manifest_path)
    partial_path = _write_predictions(
        tmp_path / "partial.jsonl", [("test-0001", fixture.completions[0])]
    )
    complete_path = _write_predictions(
        tmp_path / "complete.jsonl",
        [
            (example.example_id, fixture.completions[index])
            for index, example in enumerate(examples)
        ],
    )
    prediction_set = load_predictions(complete_path, [example.example_id for example in examples])

    with pytest.raises(EvaluationInputError, match="missing 3 test example"):
        load_predictions(partial_path, [example.example_id for example in examples])

    extra = copy.deepcopy(prediction_set.predictions)
    extra["test-9999"] = fixture.completions[0]
    tampered_set = PredictionSet(
        path=prediction_set.path,
        sha256=prediction_set.sha256,
        predictions=extra,
    )
    with pytest.raises(EvaluationInputError, match="unexpected example ID"):
        evaluate_predictions(examples, dataset_info, tampered_set)

    result: EvaluationResult = evaluate_predictions(examples, dataset_info, prediction_set)
    assert result.summary["status"] == "completed"
    assert result.summary["automatic_metrics"]["format"]["schema_valid"] == 4
    assert result.summary["automatic_metrics"]["severity"]["accuracy_on_schema_valid"] == 1.0
    assert result.summary["predictions"]["run_metadata"] == {
        "run_label": None,
        "model_name": None,
        "model_version": None,
        "harness_commit": None,
    }
