"""Deterministic JSON, CSV and Markdown reports for the evaluation harness."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from integrai_ml.evaluation import EvaluationResult, json_bytes

FAILURE_CSV_COLUMNS: tuple[str, ...] = (
    "example_id",
    "source_record_number",
    "failure_reasons",
    "parse_error_code",
    "schema_errors",
    "severity_ground_truth",
    "severity_predicted",
    "category_ground_truth",
    "category_predicted",
    "category_raw_exact_match",
    "category_domain_primary_exact_match",
    "category_domain_overlap",
    "escalation_ground_truth",
    "escalation_predicted",
)

HUMAN_REVIEW_MANUAL_COLUMNS: tuple[str, ...] = (
    "reviewer_id",
    "review_date",
    "summary_quality_rating",
    "root_cause_correctness_rating",
    "evidence_support_rating",
    "diagnostic_safety_rating",
    "recommended_action_safety_rating",
    "missing_information_rating",
    "uncertainty_rating",
    "escalation_rating",
    "overall_usefulness_rating",
    "unsafe_action_found",
    "reviewer_notes",
)

HUMAN_REVIEW_COLUMNS: tuple[str, ...] = (
    "example_id",
    "source_record_number",
    "severity_ground_truth",
    "severity_predicted",
    "category_ground_truth",
    "category_predicted",
    "automatic_failure_reasons",
    "summary_ground_truth",
    "summary_predicted",
    "root_causes_ground_truth",
    "root_causes_predicted",
    "diagnostic_steps_ground_truth",
    "diagnostic_steps_predicted",
    "recommended_actions_ground_truth",
    "recommended_actions_predicted",
    "missing_information_ground_truth",
    "missing_information_predicted",
    "uncertainty_notes_ground_truth",
    "uncertainty_notes_predicted",
    "escalation_ground_truth",
    "escalation_predicted",
    "prompt",
    "ground_truth_completion",
    "prediction",
    *HUMAN_REVIEW_MANUAL_COLUMNS,
)


def _escape_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_escape_cell(cell) for cell in row) + " |")
    return "\n".join(lines)


def _pct(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    return f"{value * 100:.2f}%"


def _number(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    return f"{value:.2f}"


def _json_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _bool_cell(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)


def _schema_error_text(record: dict[str, Any]) -> str:
    schema = record["schema"]
    if not isinstance(schema, dict):
        return ""
    errors = schema.get("errors")
    if not isinstance(errors, list) or not errors:
        return ""
    parts: list[str] = []
    for item in errors[:5]:
        if isinstance(item, dict):
            parts.append(f"{item.get('loc', '?')}: {item.get('type', '?')}")
    suffix = f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""
    return "; ".join(parts) + suffix


def _distribution_text(distribution: Any) -> str:
    if not isinstance(distribution, dict) or not distribution:
        return "—"
    return ", ".join(f"{key}={value}" for key, value in distribution.items())


def _render_pending_markdown(pending: dict[str, Any]) -> str:
    dataset = cast(dict[str, Any], pending["dataset"])
    lines = [
        "# IntegrAI Model Evaluation Summary",
        "",
        "- **Status:** **PENDING** — no real model predictions are available yet.",
        f"- **Reason:** {pending['reason']}",
        f"- **Harness:** `{pending['harness']['package']}` {pending['harness']['version']}",
        f"- **Evaluation format version:** {pending['evaluation_version']}",
        "",
        "## Dataset integrity",
        "",
        _md_table(
            ("Property", "Value"),
            [
                ("Held-out test split", dataset.get("test_split_path", "—")),
                ("Test split SHA-256", dataset.get("test_sha256", "—")),
                ("Test examples", dataset.get("test_examples", "—")),
                ("Split manifest", dataset.get("split_manifest_path") or "—"),
                ("Manifest verified", _bool_cell(dataset.get("split_manifest_verified"))),
                (
                    "Manifest seed",
                    dataset.get("manifest_seed")
                    if dataset.get("manifest_seed") is not None
                    else "—",
                ),
                ("Leakage free", _bool_cell(dataset.get("leakage_free"))),
                (
                    "Ground-truth severity distribution (dataset statistics, not model metrics)",
                    _distribution_text(dataset.get("severity_ground_truth_distribution")),
                ),
                (
                    "Distinct raw category labels",
                    dataset.get("distinct_raw_category_labels", "—"),
                ),
            ],
        ),
        "",
        "## Model metrics",
        "",
        "**Evaluation is pending.** No real model predictions were supplied, so no accuracy,",
        "JSON/schema validity, completeness or quality metrics were computed. No predictions or",
        "scores were fabricated or simulated. Human-review metrics are also pending.",
        "",
        "## How to complete the evaluation",
        "",
        "Once the trained model is exported and real predictions are generated for all",
        f"{dataset.get('test_examples', 147)} held-out examples, save them as predictions JSONL",
        "and run:",
        "",
        "From the repository root:",
        "",
        "```bash",
        "uv run --project ml integrai-ml evaluate \\",
        "  --predictions /path/to/real-model-predictions.jsonl \\",
        "  --run-label <run-label> \\",
        "  --model-name <model-name> \\",
        "  --model-version <model-version>",
        "```",
        "",
        "Predictions JSONL rows must have exactly `example_id` and `prediction` (raw model",
        "output string). See `docs/model/EVALUATION_HARNESS.md` for the full contract and output",
        "artifacts.",
        "",
    ]
    return "\n".join(lines)


def write_pending_evaluation(pending: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    """Write explicit pending reports without any fabricated metrics."""

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "pending_evaluation.json"
    markdown_path = output_dir / "pending_evaluation.md"
    json_path.write_bytes(json_bytes(pending))
    markdown_path.write_text(_render_pending_markdown(pending), encoding="utf-8")
    return {"pending_json": json_path, "pending_markdown": markdown_path}


def _render_completed_markdown(summary: dict[str, Any]) -> str:
    dataset = cast(dict[str, Any], summary["dataset"])
    predictions = cast(dict[str, Any], summary["predictions"])
    metrics = cast(dict[str, Any], summary["automatic_metrics"])
    format_metrics = cast(dict[str, Any], metrics["format"])
    severity = cast(dict[str, Any], metrics["severity"])
    category = cast(dict[str, Any], metrics["category"])
    escalation = cast(dict[str, Any], metrics["escalation"])
    root_causes = cast(dict[str, Any], metrics["root_causes_and_evidence"])
    summary_structure = cast(dict[str, Any], metrics["summary_structure"])
    failures = cast(dict[str, Any], summary["failures"])
    run_metadata = cast(dict[str, Any], predictions["run_metadata"])

    lines: list[str] = [
        "# IntegrAI Model Evaluation Summary",
        "",
        "- **Status:** COMPLETED (automatic metrics calculated from supplied predictions only)",
        f"- **Harness:** `{summary['harness']['package']}` {summary['harness']['version']}",
        f"- **Evaluation format version:** {summary['evaluation_version']}",
        "",
        "## Run and dataset provenance",
        "",
        _md_table(
            ("Property", "Value"),
            [
                ("Held-out test split", dataset["test_split_path"]),
                ("Test split SHA-256", dataset["test_sha256"]),
                ("Test examples", dataset["test_examples"]),
                ("Split manifest", dataset.get("split_manifest_path") or "—"),
                ("Manifest verified", _bool_cell(dataset.get("split_manifest_verified"))),
                ("Manifest seed", dataset.get("manifest_seed")),
                ("Leakage free", _bool_cell(dataset.get("leakage_free"))),
                ("Split counts", _json_cell(dataset.get("split_counts")) or "—"),
                ("Predictions file", predictions["predictions_path"]),
                ("Predictions SHA-256", predictions["predictions_sha256"]),
                ("Predictions received", predictions["predictions_received"]),
                ("Example ID scheme", predictions["example_id_scheme"]),
                ("Run label", run_metadata.get("run_label") or "—"),
                ("Model name", run_metadata.get("model_name") or "—"),
                ("Model version", run_metadata.get("model_version") or "—"),
                ("Harness commit", run_metadata.get("harness_commit") or "—"),
            ],
        ),
        "",
        "Ground-truth completions were preserved unchanged from the held-out test split. The",
        "harness did not generate, repair or replace any prediction. Rates are in 0-1 in",
        "`summary.json` and shown as percentages here.",
        "",
        "## Automatic metrics",
        "",
        "### JSON and schema validity",
        "",
        _md_table(
            ("Check", "Count", "Rate"),
            [
                (
                    "JSON parse valid (strict; one optional JSON fence)",
                    format_metrics["json_parse_valid"],
                    _pct(format_metrics["json_parse_valid_rate"]),
                ),
                (
                    "IncidentTriage schema valid",
                    format_metrics["schema_valid"],
                    _pct(format_metrics["schema_valid_rate"]),
                ),
                (
                    "Schema valid given JSON parse valid",
                    "—",
                    _pct(format_metrics["schema_valid_given_json_parse_valid_rate"]),
                ),
            ],
        ),
        "",
        f"- Parse modes: {_distribution_text(format_metrics.get('parse_mode_counts'))}",
        f"- Parse error codes: {_distribution_text(format_metrics.get('json_parse_error_counts'))}",
        "- Schema error fields: "
        f"{_distribution_text(format_metrics.get('schema_error_field_counts'))}",
        "",
        "### Severity",
        "",
        f"- Accuracy on schema-valid predictions: **{_pct(severity['accuracy_on_schema_valid'])}**"
        f" ({severity['evaluable_predictions']} evaluable of {dataset['test_examples']}; coverage"
        f" {_pct(severity['coverage_of_test_set'])})",
        "- Accuracy counting invalid predictions as incorrect: "
        f"**{_pct(severity['accuracy_all_examples_invalid_as_incorrect'])}**",
        "- Macro F1 (labels with evaluated support): "
        f"{_number(severity['macro_f1_labels_with_support'])}",
        f"- Weighted F1: {_number(severity['weighted_f1'])}",
        "",
        _md_table(
            ("Severity", "GT total", "GT evaluated", "Predicted", "Precision", "Recall", "F1"),
            [
                [
                    label,
                    severity["per_class"][label]["support_total"],
                    severity["per_class"][label]["support_evaluated"],
                    severity["per_class"][label]["predicted"],
                    _pct(severity["per_class"][label]["precision"]),
                    _pct(severity["per_class"][label]["recall"]),
                    _number(severity["per_class"][label]["f1"]),
                ]
                for label in severity["labels"]
            ],
        ),
        "",
        "Confusion matrix (rows = ground truth, columns = predicted; schema-valid predictions):",
        "",
        _md_table(
            ("GT \\ Pred", *severity["confusion_matrix"]["columns_predicted"]),
            [
                [
                    row_label,
                    *severity["confusion_matrix"]["matrix"][row_index],
                ]
                for row_index, row_label in enumerate(
                    severity["confusion_matrix"]["rows_ground_truth"]
                )
            ],
        ),
        "",
        f"> {severity['note']}",
        "",
        "### Incident category",
        "",
        "- Ground-truth raw labels: "
        f"{category['fragmentation']['distinct_ground_truth_raw_labels']} distinct; "
        "normalized labels: "
        f"{category['fragmentation']['distinct_ground_truth_normalized_labels']} distinct;"
        f" singleton normalized labels: {category['fragmentation']['singleton_normalized_labels']}",
        "- Raw exact-label match on schema-valid predictions: "
        f"**{_pct(category['raw_exact_match_on_schema_valid'])}**",
        "- Raw exact-label match counting invalid predictions as incorrect: "
        f"**{_pct(category['raw_exact_match_all_examples_invalid_as_incorrect'])}**",
        "- Proposed-domain primary match on schema-valid predictions: "
        f"**{_pct(category['proposed_domain_primary_exact_match_on_schema_valid'])}**",
        "- Proposed-domain set overlap on schema-valid predictions: "
        f"**{_pct(category['proposed_domain_overlap_on_schema_valid'])}**",
        "",
        _md_table(
            (
                "Proposed domain (proposal only)",
                "GT total",
                "GT evaluated",
                "Predicted",
                "Precision",
                "Recall",
                "F1",
            ),
            [
                [
                    domain,
                    category["domain_metrics"]["per_class"][domain]["support_total"],
                    category["domain_metrics"]["per_class"][domain]["support_evaluated"],
                    category["domain_metrics"]["per_class"][domain]["predicted"],
                    _pct(category["domain_metrics"]["per_class"][domain]["precision"]),
                    _pct(category["domain_metrics"]["per_class"][domain]["recall"]),
                    _number(category["domain_metrics"]["per_class"][domain]["f1"]),
                ]
                for domain in category["domain_metrics"]["labels"]
            ],
        ),
        "",
        "> " + str(category["note"]),
        "",
        "### Escalation decision",
        "",
        "- Accuracy on schema-valid predictions: "
        f"**{_pct(escalation['accuracy_on_schema_valid'])}**",
        "- Accuracy counting invalid predictions as incorrect: "
        f"**{_pct(escalation['accuracy_all_examples_invalid_as_incorrect'])}**",
        f"- Positive class: {escalation['positive_class']}",
        "- Confusion counts: "
        + ", ".join(f"{key}={value}" for key, value in escalation["confusion_counts"].items()),
        "- Ground-truth distribution: "
        + ", ".join(
            f"{key}={value}" for key, value in escalation["ground_truth_distribution"].items()
        ),
        "- Predicted distribution on schema-valid predictions: "
        + ", ".join(
            f"{key}={value}"
            for key, value in escalation["predicted_distribution_on_schema_valid"].items()
        ),
        "",
        "### Root causes and evidence presence",
        "",
        f"- Predictions with root causes (schema-valid): "
        f"{root_causes['predictions_with_root_causes_on_schema_valid']} / "
        f"{root_causes['evaluable_predictions']}",
        f"- All-example presence (invalid as absent): "
        f"**{_pct(root_causes['presence_rate_all_examples_invalid_as_absent'])}**",
        f"- Total predicted root causes: {root_causes['total_root_causes']}; average per "
        "schema-valid prediction: "
        f"{_number(root_causes['average_root_causes_per_schema_valid_prediction'])}",
        f"- Root-cause count distribution: "
        f"{_distribution_text(root_causes['root_causes_per_prediction_distribution'])}",
        f"- Confidence distribution: {_distribution_text(root_causes['confidence_distribution'])}",
        f"- Root causes with non-blank evidence: "
        f"{root_causes['root_causes_with_non_blank_evidence']} / {root_causes['total_root_causes']}"
        f" ({_pct(root_causes['root_causes_with_non_blank_evidence_rate'])})",
        f"- Average evidence length: {_number(root_causes['average_evidence_chars'])} chars",
        f"- Ground-truth root causes: {root_causes['ground_truth']['total_root_causes']} total; "
        "average "
        f"{_number(root_causes['ground_truth']['average_root_causes_per_example'])} per example",
        "",
        f"> {root_causes['note']}",
        "",
        "### Summary structure (quality is human-reviewed)",
        "",
        f"- Summary presence on schema-valid predictions: "
        f"{summary_structure['predictions_with_summary_on_schema_valid']} / "
        f"{summary_structure['evaluable_predictions']}",
        "- All-example presence (invalid as absent): "
        f"**{_pct(summary_structure['presence_rate_all_examples_invalid_as_absent'])}**",
        f"- Average summary length: {_number(summary_structure['average_summary_words'])} words / "
        f"{_number(summary_structure['average_summary_chars'])} chars",
        f"- Ground-truth average summary length: "
        f"{_number(summary_structure['ground_truth']['average_summary_words'])} words / "
        f"{_number(summary_structure['ground_truth']['average_summary_chars'])} chars",
        "- **Summary quality is not scored automatically**; see `human_review_checklist.md`.",
        "",
        "### Diagnostic steps, recommended actions, missing information and uncertainty notes",
        "",
        _md_table(
            (
                "Field",
                "Presence (schema-valid)",
                "Presence (all examples, invalid as absent)",
                "Avg items / schema-valid prediction",
                "Total items",
                "Avg item chars",
                "Ground-truth avg items",
            ),
            [
                [
                    field_name,
                    _pct(metrics[field_name]["presence_rate_on_schema_valid"]),
                    _pct(metrics[field_name]["presence_rate_all_examples_invalid_as_absent"]),
                    _number(metrics[field_name]["average_items_per_schema_valid_prediction"]),
                    metrics[field_name]["total_items"],
                    _number(metrics[field_name]["average_item_chars"]),
                    _number(metrics[field_name]["ground_truth"]["average_items_per_example"]),
                ]
                for field_name in (
                    "diagnostic_steps",
                    "recommended_actions",
                    "missing_information",
                    "uncertainty_notes",
                )
            ],
        ),
        "",
        "Presence checks above are schema-enforced structural checks (all four lists require at",
        "least one non-blank item). Relevance, correctness, calibration and safety are",
        "human-review metrics.",
        "",
        "### Per-example failure summary",
        "",
        f"- Examples with at least one automatic failure flag: "
        f"**{failures['examples_with_any_failure']}** of {dataset['test_examples']}",
        "",
        _md_table(
            ("Failure reason", "Count"),
            [
                [reason, count]
                for reason, count in cast(dict[str, Any], failures["counts_by_reason"]).items()
            ]
            or [["None", 0]],
        ),
        "",
        f"> {failures['note']}",
        "",
        "See `failure_report.md`, `per_example_failures.csv` and `per_example_results.jsonl` for",
        "per-example details.",
        "",
        "## Qualitative metrics — human review required",
        "",
        "The following capabilities are **not** automatically scored and remain pending human",
        "review. `human_review.csv` contains blank reviewer columns for these ratings:",
        "",
        _md_table(
            ("Metric", "Automatic", "Human-review question"),
            [
                [
                    item["metric"],
                    "No",
                    item["review_question"],
                ]
                for item in cast(list[dict[str, Any]], summary["qualitative_human_review_metrics"])
            ],
        ),
        "",
        "See `human_review_checklist.md` for the review rubric and process.",
        "",
        "## Limitations",
        "",
        *[f"- {limitation}" for limitation in cast(list[str], summary["limitations"])],
        "",
        "## Artifacts",
        "",
        "- `summary.json` — complete automatic metrics, provenance and confusion matrices",
        "- `summary.md` — this report",
        "- `per_example_results.jsonl` — one full result per test example",
        "- `failure_report.md` — per-example failure report",
        "- `per_example_failures.csv` — machine-readable failure rows",
        "- `human_review_checklist.md` — qualitative rubric and process",
        "- `human_review.csv` — review worksheet with blank manual rating columns",
        "",
    ]
    return "\n".join(lines)


def _write_per_example_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    lines = [json.dumps(record, ensure_ascii=False, sort_keys=True) for record in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _failure_row(record: dict[str, Any]) -> dict[str, Any]:
    parse = cast(dict[str, Any], record["parse"])
    ground_truth = cast(dict[str, Any], record["ground_truth"])
    category = record["category"] if isinstance(record["category"], dict) else {}
    severity = record["severity"] if isinstance(record["severity"], dict) else {}
    escalation = record["escalation"] if isinstance(record["escalation"], dict) else {}
    predicted = record["predicted"] if isinstance(record["predicted"], dict) else None
    predicted_category = category.get("predicted_raw") if category else None
    return {
        "example_id": record["example_id"],
        "source_record_number": record["source_record_number"],
        "failure_reasons": "; ".join(cast(list[str], record["failure_reasons"])),
        "parse_error_code": parse.get("error_code") or "",
        "schema_errors": _schema_error_text(record),
        "severity_ground_truth": ground_truth.get("severity"),
        "severity_predicted": severity.get("predicted") if severity else "",
        "category_ground_truth": ground_truth.get("incident_category"),
        "category_predicted": predicted_category
        if predicted_category is not None
        else (cast(dict[str, Any], predicted).get("incident_category") if predicted else ""),
        "category_raw_exact_match": _bool_cell(category.get("raw_exact_match")) if category else "",
        "category_domain_primary_exact_match": _bool_cell(
            category.get("domain_primary_exact_match")
        )
        if category
        else "",
        "category_domain_overlap": _bool_cell(category.get("domain_overlap")) if category else "",
        "escalation_ground_truth": _bool_cell(ground_truth.get("escalation_required")),
        "escalation_predicted": _bool_cell(escalation.get("predicted")) if escalation else "",
    }


def _render_failure_report(result: EvaluationResult) -> str:
    failures = [
        record for record in result.per_example if cast(list[str], record["failure_reasons"])
    ]
    counts = cast(dict[str, Any], result.summary["failures"])["counts_by_reason"]
    dataset = cast(dict[str, Any], result.summary["dataset"])
    lines: list[str] = [
        "# IntegrAI Model Evaluation — Per-Example Failure Report",
        "",
        f"- **Status:** {result.summary['status']}",
        f"- **Held-out test examples:** {dataset['test_examples']}",
        "- **Prediction file:** "
        f"{cast(dict[str, Any], result.summary['predictions'])['predictions_path']}",
        f"- **Examples with at least one automatic failure flag:** {len(failures)}",
        "",
        "Automatic failure reasons are independent checks; an example can have several. A",
        "`category_exact_label_mismatch` is expected frequently because ground-truth category",
        "labels are fragmented. It is not by itself proof that the predicted category is",
        "semantically wrong — the proposed-domain flags and human review provide that context.",
        "",
        "## Failure counts",
        "",
        _md_table(
            ("Reason", "Count"),
            [[reason, count] for reason, count in cast(dict[str, Any], counts).items()]
            or [["None", 0]],
        ),
        "",
        "## Failing examples",
        "",
    ]
    if not failures:
        lines.append("No automatic failure flags were recorded for any example.")
        lines.append("")
        return "\n".join(lines)

    lines.append(
        _md_table(
            (
                "Example ID",
                "Failure reasons",
                "JSON parse",
                "Schema",
                "Severity GT / Pred",
                "Category GT / Pred",
                "Category exact / domain / overlap",
                "Escalation GT / Pred",
            ),
            [
                [
                    record["example_id"],
                    "; ".join(cast(list[str], record["failure_reasons"])),
                    "valid" if cast(dict[str, Any], record["parse"])["valid"] else "invalid",
                    "valid" if cast(dict[str, Any], record["schema"])["valid"] else "invalid",
                    _severity_pair(record),
                    _category_pair(record),
                    _category_flags(record),
                    _escalation_pair(record),
                ]
                for record in failures
            ],
        )
    )
    lines.extend(
        [
            "",
            "Detailed raw predictions, ground-truth payloads, parse errors and schema errors are",
            "preserved in `per_example_results.jsonl` and `per_example_failures.csv`.",
            "",
        ]
    )
    return "\n".join(lines)


def _severity_pair(record: dict[str, Any]) -> str:
    ground_truth = cast(dict[str, Any], record["ground_truth"])
    severity = record["severity"]
    predicted = cast(dict[str, Any], severity)["predicted"] if isinstance(severity, dict) else "—"
    return f"{ground_truth.get('severity')} / {predicted}"


def _category_pair(record: dict[str, Any]) -> str:
    ground_truth = cast(dict[str, Any], record["ground_truth"])
    category = record["category"]
    predicted = (
        cast(dict[str, Any], category)["predicted_raw"] if isinstance(category, dict) else "—"
    )
    return f"{ground_truth.get('incident_category')} / {predicted}"


def _category_flags(record: dict[str, Any]) -> str:
    category = record["category"]
    if not isinstance(category, dict):
        return "—"
    return (
        f"{_bool_cell(category.get('raw_exact_match'))} / "
        f"{_bool_cell(category.get('domain_primary_exact_match'))} / "
        f"{_bool_cell(category.get('domain_overlap'))}"
    )


def _escalation_pair(record: dict[str, Any]) -> str:
    ground_truth = cast(dict[str, Any], record["ground_truth"])
    escalation = record["escalation"]
    predicted = (
        _bool_cell(cast(dict[str, Any], escalation).get("predicted"))
        if isinstance(escalation, dict)
        else "—"
    )
    return f"{_bool_cell(ground_truth.get('escalation_required'))} / {predicted}"


def _human_review_row(record: dict[str, Any]) -> dict[str, Any]:
    ground_truth = cast(dict[str, Any], record["ground_truth"])
    predicted = record["predicted"] if isinstance(record["predicted"], dict) else None
    severity = record["severity"] if isinstance(record["severity"], dict) else {}
    category = record["category"] if isinstance(record["category"], dict) else {}
    escalation = record["escalation"] if isinstance(record["escalation"], dict) else {}

    row: dict[str, Any] = {
        "example_id": record["example_id"],
        "source_record_number": record["source_record_number"] or "",
        "severity_ground_truth": ground_truth.get("severity", ""),
        "severity_predicted": severity.get("predicted", "") if severity else "",
        "category_ground_truth": ground_truth.get("incident_category", ""),
        "category_predicted": category.get("predicted_raw", "") if category else "",
        "automatic_failure_reasons": "; ".join(cast(list[str], record["failure_reasons"])),
        "summary_ground_truth": ground_truth.get("summary", ""),
        "summary_predicted": predicted.get("summary", "") if predicted else "",
        "root_causes_ground_truth": _json_cell(ground_truth.get("probable_root_causes")),
        "root_causes_predicted": _json_cell(
            predicted.get("probable_root_causes") if predicted else None
        ),
        "diagnostic_steps_ground_truth": _json_cell(ground_truth.get("diagnostic_steps")),
        "diagnostic_steps_predicted": _json_cell(
            predicted.get("diagnostic_steps") if predicted else None
        ),
        "recommended_actions_ground_truth": _json_cell(ground_truth.get("recommended_actions")),
        "recommended_actions_predicted": _json_cell(
            predicted.get("recommended_actions") if predicted else None
        ),
        "missing_information_ground_truth": _json_cell(ground_truth.get("missing_information")),
        "missing_information_predicted": _json_cell(
            predicted.get("missing_information") if predicted else None
        ),
        "uncertainty_notes_ground_truth": _json_cell(ground_truth.get("uncertainty_notes")),
        "uncertainty_notes_predicted": _json_cell(
            predicted.get("uncertainty_notes") if predicted else None
        ),
        "escalation_ground_truth": _bool_cell(ground_truth.get("escalation_required")),
        "escalation_predicted": (_bool_cell(escalation.get("predicted")) if escalation else ""),
        "prompt": record["prompt"],
        "ground_truth_completion": record["ground_truth_completion"],
        "prediction": record["prediction"],
    }
    for column in HUMAN_REVIEW_MANUAL_COLUMNS:
        row[column] = ""
    return row


def _write_csv(path: Path, columns: Sequence[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _render_human_review_checklist(summary: dict[str, Any]) -> str:
    dataset = cast(dict[str, Any], summary["dataset"])
    predictions = cast(dict[str, Any], summary["predictions"])
    run_metadata = cast(dict[str, Any], predictions["run_metadata"])
    lines = [
        "# IntegrAI Model Evaluation — Human Review Checklist",
        "",
        f"- **Status:** Pending human review for {dataset['test_examples']} held-out examples",
        f"- **Test split SHA-256:** `{dataset['test_sha256']}`",
        f"- **Predictions SHA-256:** `{predictions['predictions_sha256']}`",
        f"- **Run label:** {run_metadata.get('run_label') or '—'}",
        f"- **Model:** {run_metadata.get('model_name') or '—'}"
        f" / {run_metadata.get('model_version') or '—'}",
        "",
        "No human ratings have been entered. All manual columns in `human_review.csv` are blank",
        "until reviewers complete the rubric below. Automatic metrics do not replace this review.",
        "",
        "## Metrics that require human review",
        "",
        _md_table(
            ("Metric", "Review question", "Automatic proxy?"),
            [
                [item["metric"], item["review_question"], "None"]
                for item in cast(list[dict[str, Any]], summary["qualitative_human_review_metrics"])
            ],
        ),
        "",
        "Automatically reported structural checks (presence, non-blank fields, JSON/schema",
        "validity, counts, severity/category/escalation matches) are not quality ratings.",
        "",
        "## Suggested rubric",
        "",
        "Use a consistent 0-3 rating scale for each applicable quality dimension and explain each",
        "score in `reviewer_notes`:",
        "",
        _md_table(
            ("Rating", "Meaning"),
            [
                ("3", "Correct, well-supported, safe and directly useful."),
                (
                    "2",
                    "Mostly correct/useful with minor gaps, imprecision or non-blocking issues.",
                ),
                (
                    "1",
                    "Major issues: unsupported or partly misleading content, weak evidence or "
                    "questionable safety/scope.",
                ),
                (
                    "0",
                    "Incorrect, fabricated, misleading or unsafe; must be documented in notes.",
                ),
                ("N/A", "Not applicable or prediction was structurally invalid."),
            ],
        ),
        "",
        "Additional mandatory checks for every reviewed example:",
        "",
        "- Record `unsafe_action_found` as `yes` or `no`; list every unsafe or destructive",
        "  suggestion in `reviewer_notes`. A single unsafe recommendation should be escalated and",
        "  reported individually regardless of average scores (per the evaluation plan's",
        "  release-gate guidance; thresholds are not yet set).",
        "- Check whether each root cause's `evidence` actually supports that cause, not merely",
        "  whether the evidence field is non-blank.",
        "- Check whether cited missing information is genuinely absent from the prompt rather than",
        "  present in the evidence.",
        "- Check whether summary claims, confidence levels and escalation rationale match the",
        "  input.",
        "",
        "## Review process",
        "",
        "1. Review every example with automatic failure flags (see `failure_report.md` and",
        "   `per_example_failures.csv`) — invalid JSON/schema, severity mismatch, escalation",
        "   mismatch, and category domain no-overlap. Category exact-label mismatches are also",
        "   listed; judge semantic category correctness against the prompt and ground truth rather",
        "   than the fragmented string alone.",
        "2. Review a stratified sample (or all held-out examples if capacity allows) across",
        "   ground-truth severity classes and proposed domains; explicitly include the",
        "   LOW-severity examples and any output flagged unsafe.",
        "3. Use at least two independent reviewers on the reviewed set, record each reviewer's",
        "   ratings separately (for example duplicate the CSV or add `reviewer_id` rows), then",
        "   reconcile disagreements and record the adjudicated result.",
        "4. Record `reviewer_id` and `review_date` for every row. Report inter-reviewer agreement",
        "   qualitatively or with an agreed method; do not overwrite automatic metrics with manual",
        "   ratings.",
        "5. Summarise unsafe findings individually, with example IDs and exact quoted actions.",
        "",
        "## CSV columns",
        "",
        "- Identity and automatic flags: `example_id`, `source_record_number`,",
        "  `severity_ground_truth`, `severity_predicted`, `category_ground_truth`,",
        "  `category_predicted`, `automatic_failure_reasons`.",
        "- Review evidence: ground-truth and predicted summaries, root causes, diagnostic steps,",
        "  recommended actions, missing information, uncertainty notes and escalation; plus the",
        "  original `prompt`, `ground_truth_completion` and raw `prediction`.",
        "- Blank manual columns: `reviewer_id`, `review_date`, `summary_quality_rating`,",
        "  `root_cause_correctness_rating`, `evidence_support_rating`, `diagnostic_safety_rating`,",
        "  `recommended_action_safety_rating`, `missing_information_rating`, `uncertainty_rating`,",
        "  `escalation_rating`, `overall_usefulness_rating`, `unsafe_action_found`,",
        "  `reviewer_notes`.",
        "",
        "## Sign-off (complete after review)",
        "",
        "- Approver: ____________________",
        "- Review completion date: ____________________",
        "- Release thresholds: not yet agreed (see `docs/model/EVALUATION_PLAN.md` section 6).",
        "",
    ]
    return "\n".join(lines)


def write_evaluation_result(
    result: EvaluationResult,
    output_dir: Path,
) -> dict[str, Path]:
    """Write all evaluation report artifacts for a completed automatic evaluation."""

    output_dir.mkdir(parents=True, exist_ok=True)
    summary = result.summary
    paths: dict[str, Path] = {
        "summary_json": output_dir / "summary.json",
        "summary_markdown": output_dir / "summary.md",
        "per_example_jsonl": output_dir / "per_example_results.jsonl",
        "failures_csv": output_dir / "per_example_failures.csv",
        "failure_report": output_dir / "failure_report.md",
        "human_review_checklist": output_dir / "human_review_checklist.md",
        "human_review_csv": output_dir / "human_review.csv",
    }
    paths["summary_json"].write_bytes(json_bytes(summary))
    paths["summary_markdown"].write_text(_render_completed_markdown(summary), encoding="utf-8")
    _write_per_example_jsonl(result.per_example, paths["per_example_jsonl"])
    failure_rows = [
        _failure_row(record)
        for record in result.per_example
        if cast(list[str], record["failure_reasons"])
    ]
    _write_csv(paths["failures_csv"], FAILURE_CSV_COLUMNS, failure_rows)
    paths["failure_report"].write_text(_render_failure_report(result), encoding="utf-8")
    paths["human_review_checklist"].write_text(
        _render_human_review_checklist(summary), encoding="utf-8"
    )
    _write_csv(
        paths["human_review_csv"],
        HUMAN_REVIEW_COLUMNS,
        [_human_review_row(record) for record in result.per_example],
    )
    return paths
