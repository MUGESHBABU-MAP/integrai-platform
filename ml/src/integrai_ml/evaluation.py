"""Deterministic evaluation harness for real Incidents Triage model predictions.

The harness reads the existing held-out test split and a predictions JSONL file produced
by a real model call. It never generates predictions, never calls a model runtime and
never repairs invalid model output. Metrics are computed over the supplied predictions
only; qualitative capabilities are explicitly routed to human review.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from integrai_ml import __version__
from integrai_ml.parsing import (
    CompletionParseError,
    parse_completion,
    serialize_jsonl_record,
    strict_json_loads,
)
from integrai_ml.schema import (
    ROOT_CAUSE_CONFIDENCES,
    SEVERITIES,
    IncidentTriage,
)
from integrai_ml.taxonomy import TAXONOMY_DOMAINS, UNCLASSIFIED_DOMAIN, propose_category_mapping

DEFAULT_TEST_PATH = Path("data/splits/test.jsonl")
DEFAULT_SPLIT_MANIFEST_PATH = Path("data/splits/split_manifest.json")
DEFAULT_EVALUATION_DIR = Path("reports/evaluation")
EVALUATION_VERSION = 1
PREDICTION_FIELDS = frozenset({"example_id", "prediction"})
CATEGORY_DOMAINS: tuple[str, ...] = (
    *(domain.name for domain in TAXONOMY_DOMAINS),
    UNCLASSIFIED_DOMAIN,
)


class EvaluationInputError(ValueError):
    """Raised when the test split, manifest or prediction file is invalid."""


@dataclass(frozen=True)
class EvaluationExample:
    """One held-out test example with preserved ground-truth completion."""

    example_id: str
    source_record_number: int | None
    prompt: str
    prompt_sha256: str
    ground_truth_completion: str
    ground_truth: IncidentTriage


@dataclass(frozen=True)
class DatasetInfo:
    """Traceable dataset metadata captured for an evaluation run."""

    test_path: str
    test_sha256: str
    test_examples: int
    split_manifest_path: str | None
    manifest_verified: bool
    manifest_seed: int | None
    leakage_free: bool | None
    split_counts: dict[str, int] | None


@dataclass(frozen=True)
class PredictionSet:
    """Validated predictions keyed by stable test-split example ID."""

    path: str
    sha256: str
    predictions: dict[str, str]


@dataclass(frozen=True)
class ScoredExample:
    """Automatic per-example checks before serialisation."""

    example: EvaluationExample
    prediction: str
    parse_valid: bool
    parse_mode: str | None
    parse_fence_removed: bool | None
    parse_error_code: str | None
    parse_error: str | None
    triage: IncidentTriage | None
    schema_errors: tuple[dict[str, Any], ...]
    gt_proposal: dict[str, Any] | None
    pred_proposal: dict[str, Any] | None
    category_exact_match: bool | None
    category_domain_primary_match: bool | None
    category_domain_overlap: bool | None
    severity_match: bool | None
    escalation_match: bool | None
    failure_reasons: tuple[str, ...]


@dataclass(frozen=True)
class EvaluationResult:
    """Evaluation summary and per-example records ready for report writing."""

    summary: dict[str, Any]
    per_example: list[dict[str, Any]]


def sha256_text(value: str) -> str:
    """Return the SHA-256 hex digest of a UTF-8 string."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 6)


def _average(values: list[int]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def _count_distribution(values: list[int]) -> dict[str, int]:
    counts = Counter(values)
    return {str(key): counts[key] for key in sorted(counts)}


def _average_metric(values: list[float], weights: list[int] | None = None) -> float | None:
    if not values:
        return None
    if weights is None:
        return round(sum(values) / len(values), 6)
    total_weight = sum(weights)
    if total_weight == 0:
        return None
    return round(
        sum(value * weight for value, weight in zip(values, weights, strict=True)) / total_weight,
        6,
    )


def _normalize_category_label(value: str) -> str:
    return " ".join(value.split()).casefold()


def _validation_errors(error: ValidationError) -> list[dict[str, Any]]:
    details = error.errors(include_url=False, include_context=False, include_input=False)
    return [
        {
            "loc": ".".join(str(part) for part in detail["loc"]) or "<root>",
            "type": str(detail["type"]),
            "msg": str(detail["msg"]),
        }
        for detail in details
    ]


def _domain_set(proposal: dict[str, Any]) -> frozenset[str]:
    matched = proposal.get("matched_domains")
    if isinstance(matched, list) and matched:
        return frozenset(str(item) for item in matched)
    return frozenset({str(proposal["proposed_category"])})


def _find_test_hash(output_hashes: dict[str, Any]) -> str | None:
    direct = output_hashes.get("data/splits/test.jsonl")
    if isinstance(direct, str):
        return direct
    for key, value in output_hashes.items():
        if isinstance(key, str) and key.endswith("test.jsonl") and isinstance(value, str):
            return value
    return None


def _load_manifest(
    *,
    test_sha256: str,
    line_count: int,
    split_manifest_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        manifest_raw = strict_json_loads(split_manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise EvaluationInputError(
            f"Unable to read split manifest {split_manifest_path}: {error}"
        ) from error
    if not isinstance(manifest_raw, dict):
        raise EvaluationInputError("Split manifest must be a JSON object.")

    leakage = manifest_raw.get("leakage_checks")
    if not isinstance(leakage, dict) or leakage.get("leakage_free") is not True:
        raise EvaluationInputError("Split manifest does not report leakage_free=true.")

    counts = manifest_raw.get("counts")
    by_split = counts.get("by_split") if isinstance(counts, dict) else None
    manifest_test_count = by_split.get("test") if isinstance(by_split, dict) else None
    if manifest_test_count != line_count:
        raise EvaluationInputError(
            "Split manifest test count "
            f"({manifest_test_count!r}) does not match test file line count ({line_count})."
        )

    output_hashes = manifest_raw.get("output_files_sha256")
    expected_test_hash = _find_test_hash(output_hashes) if isinstance(output_hashes, dict) else None
    if expected_test_hash is None:
        raise EvaluationInputError("Split manifest has no test.jsonl SHA-256 entry.")
    if expected_test_hash != test_sha256:
        raise EvaluationInputError(
            "Test split SHA-256 does not match split manifest: "
            f"expected {expected_test_hash}, found {test_sha256}."
        )

    records_raw = manifest_raw.get("records")
    if not isinstance(records_raw, list):
        raise EvaluationInputError("Split manifest records must be a list.")
    manifest_records: list[dict[str, Any]] = []
    for record in records_raw:
        if isinstance(record, dict) and record.get("split") == "test":
            manifest_records.append(record)
    if len(manifest_records) != line_count:
        raise EvaluationInputError(
            "Split manifest test record count does not match test file line count."
        )

    seed = manifest_raw.get("seed")
    if seed is not None and not isinstance(seed, int):
        raise EvaluationInputError("Split manifest seed must be an integer.")

    split_counts_raw = by_split if isinstance(by_split, dict) else {}
    split_counts = {
        str(split): int(count)
        for split, count in split_counts_raw.items()
        if isinstance(split, str) and isinstance(count, int)
    }
    info = {
        "manifest_seed": seed,
        "leakage_free": True,
        "split_counts": split_counts,
    }
    return manifest_records, info


def load_test_examples(
    test_path: Path = DEFAULT_TEST_PATH,
    split_manifest_path: Path | None = DEFAULT_SPLIT_MANIFEST_PATH,
) -> tuple[list[EvaluationExample], DatasetInfo]:
    """Load and integrity-check the held-out test split without changing it."""

    try:
        raw_bytes = test_path.read_bytes()
    except OSError as error:
        raise EvaluationInputError(f"Unable to read test split {test_path}: {error}") from error
    test_sha256 = _sha256_bytes(raw_bytes)
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise EvaluationInputError("Test split is not valid UTF-8.") from error
    lines = text.splitlines()
    if not lines:
        raise EvaluationInputError("Test split is empty.")

    manifest_records: list[dict[str, Any]] | None = None
    manifest_seed: int | None = None
    leakage_free: bool | None = None
    split_counts: dict[str, int] | None = None
    if split_manifest_path is not None:
        manifest_records, manifest_info = _load_manifest(
            test_sha256=test_sha256,
            line_count=len(lines),
            split_manifest_path=split_manifest_path,
        )
        manifest_seed = manifest_info["manifest_seed"]
        leakage_free = manifest_info["leakage_free"]
        split_counts = manifest_info["split_counts"]

    examples: list[EvaluationExample] = []
    for index, line in enumerate(lines, start=1):
        example_id = f"test-{index:04d}"
        if not line.strip():
            raise EvaluationInputError(f"Test split line {index} is blank.")
        try:
            record = strict_json_loads(line)
        except ValueError as error:
            raise EvaluationInputError(
                f"Test split line {index} is not valid JSON: {error}"
            ) from error
        if not isinstance(record, dict):
            raise EvaluationInputError(f"Test split line {index} is not a JSON object.")
        prompt = record.get("enhanced_prompt")
        completion = record.get("enhanced_completion")
        if not isinstance(prompt, str) or not isinstance(completion, str):
            raise EvaluationInputError(
                f"Test split line {index} must have string enhanced_prompt and enhanced_completion."
            )

        source_record_number: int | None = None
        if manifest_records is not None:
            manifest_record = manifest_records[index - 1]
            if manifest_record.get("prompt_sha256") != sha256_text(prompt):
                raise EvaluationInputError(
                    f"Test split line {index} prompt hash does not match split manifest."
                )
            if manifest_record.get("completion_sha256") != sha256_text(completion):
                raise EvaluationInputError(
                    f"Test split line {index} completion hash does not match split manifest."
                )
            if manifest_record.get("example_sha256") != sha256_text(serialize_jsonl_record(record)):
                raise EvaluationInputError(
                    f"Test split line {index} example hash does not match split manifest."
                )
            raw_source_number = manifest_record.get("source_record_number")
            if isinstance(raw_source_number, int):
                source_record_number = raw_source_number

        try:
            parsed = parse_completion(completion)
            ground_truth = IncidentTriage.model_validate(parsed.payload)
        except (CompletionParseError, ValidationError) as error:
            raise EvaluationInputError(
                f"Test split line {index} ground-truth completion is invalid: {error}"
            ) from error

        examples.append(
            EvaluationExample(
                example_id=example_id,
                source_record_number=source_record_number,
                prompt=prompt,
                prompt_sha256=sha256_text(prompt),
                ground_truth_completion=completion,
                ground_truth=ground_truth,
            )
        )

    dataset_info = DatasetInfo(
        test_path=str(test_path),
        test_sha256=test_sha256,
        test_examples=len(examples),
        split_manifest_path=str(split_manifest_path) if split_manifest_path is not None else None,
        manifest_verified=manifest_records is not None,
        manifest_seed=manifest_seed,
        leakage_free=leakage_free,
        split_counts=split_counts,
    )
    return examples, dataset_info


def load_predictions(
    predictions_path: Path,
    expected_example_ids: list[str],
) -> PredictionSet:
    """Load strict predictions JSONL; require exactly one prediction per test example."""

    try:
        raw_bytes = predictions_path.read_bytes()
    except OSError as error:
        raise EvaluationInputError(
            f"Unable to read predictions file {predictions_path}: {error}"
        ) from error
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as error:
        raise EvaluationInputError("Predictions file is not valid UTF-8.") from error

    expected = set(expected_example_ids)
    predictions: dict[str, str] = {}
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise EvaluationInputError(f"Predictions line {line_number} is blank.")
        try:
            record = strict_json_loads(line)
        except ValueError as error:
            raise EvaluationInputError(
                f"Predictions line {line_number} is not valid JSON: {error}"
            ) from error
        if not isinstance(record, dict):
            raise EvaluationInputError(f"Predictions line {line_number} must be a JSON object.")
        if set(record) != PREDICTION_FIELDS:
            raise EvaluationInputError(
                f"Predictions line {line_number} must contain exactly the fields "
                "example_id and prediction."
            )
        example_id = record["example_id"]
        prediction = record["prediction"]
        if not isinstance(example_id, str) or not example_id:
            raise EvaluationInputError(
                f"Predictions line {line_number} example_id must be a non-empty string."
            )
        if not isinstance(prediction, str):
            raise EvaluationInputError(
                f"Predictions line {line_number} prediction must be the raw model output string."
            )
        if example_id not in expected:
            raise EvaluationInputError(
                f"Predictions line {line_number} references unknown example_id {example_id!r}."
            )
        if example_id in predictions:
            raise EvaluationInputError(
                f"Predictions line {line_number} duplicates example_id {example_id!r}."
            )
        predictions[example_id] = prediction

    missing = [example_id for example_id in expected_example_ids if example_id not in predictions]
    if missing:
        preview = ", ".join(missing[:5])
        suffix = "..." if len(missing) > 5 else ""
        raise EvaluationInputError(
            f"Predictions file is missing {len(missing)} test example(s): {preview}{suffix}"
        )

    return PredictionSet(
        path=str(predictions_path),
        sha256=_sha256_bytes(raw_bytes),
        predictions=predictions,
    )


def _score_example(example: EvaluationExample, prediction: str) -> ScoredExample:
    try:
        parsed = parse_completion(prediction)
    except CompletionParseError as error:
        return ScoredExample(
            example=example,
            prediction=prediction,
            parse_valid=False,
            parse_mode=None,
            parse_fence_removed=None,
            parse_error_code=error.code,
            parse_error=error.message,
            triage=None,
            schema_errors=(),
            gt_proposal=None,
            pred_proposal=None,
            category_exact_match=None,
            category_domain_primary_match=None,
            category_domain_overlap=None,
            severity_match=None,
            escalation_match=None,
            failure_reasons=("json_parse_invalid",),
        )

    try:
        triage = IncidentTriage.model_validate(parsed.payload)
    except ValidationError as error:
        return ScoredExample(
            example=example,
            prediction=prediction,
            parse_valid=True,
            parse_mode=parsed.parse_mode,
            parse_fence_removed=parsed.fence_removed,
            parse_error_code=None,
            parse_error=None,
            triage=None,
            schema_errors=tuple(_validation_errors(error)),
            gt_proposal=None,
            pred_proposal=None,
            category_exact_match=None,
            category_domain_primary_match=None,
            category_domain_overlap=None,
            severity_match=None,
            escalation_match=None,
            failure_reasons=("schema_invalid",),
        )

    ground_truth = example.ground_truth
    gt_proposal = propose_category_mapping(ground_truth.incident_category)
    pred_proposal = propose_category_mapping(triage.incident_category)
    gt_domains = _domain_set(gt_proposal)
    pred_domains = _domain_set(pred_proposal)
    category_exact_match = _normalize_category_label(
        ground_truth.incident_category
    ) == _normalize_category_label(triage.incident_category)
    category_domain_primary_match = (
        gt_proposal["proposed_category"] == pred_proposal["proposed_category"]
    )
    category_domain_overlap = bool(gt_domains & pred_domains)
    severity_match = str(ground_truth.severity) == str(triage.severity)
    escalation_match = ground_truth.escalation_required == triage.escalation_required

    failure_reasons: list[str] = []
    if not category_exact_match:
        failure_reasons.append("category_exact_label_mismatch")
    if not category_domain_primary_match:
        failure_reasons.append("category_domain_primary_mismatch")
    if not category_domain_overlap:
        failure_reasons.append("category_domain_no_overlap")
    if not severity_match:
        failure_reasons.append("severity_mismatch")
    if not escalation_match:
        failure_reasons.append("escalation_mismatch")

    return ScoredExample(
        example=example,
        prediction=prediction,
        parse_valid=True,
        parse_mode=parsed.parse_mode,
        parse_fence_removed=parsed.fence_removed,
        parse_error_code=None,
        parse_error=None,
        triage=triage,
        schema_errors=(),
        gt_proposal=gt_proposal,
        pred_proposal=pred_proposal,
        category_exact_match=category_exact_match,
        category_domain_primary_match=category_domain_primary_match,
        category_domain_overlap=category_domain_overlap,
        severity_match=severity_match,
        escalation_match=escalation_match,
        failure_reasons=tuple(failure_reasons),
    )


def _per_example_record(scored: ScoredExample) -> dict[str, Any]:
    example = scored.example
    triage = scored.triage
    record: dict[str, Any] = {
        "example_id": example.example_id,
        "source_record_number": example.source_record_number,
        "prompt_sha256": example.prompt_sha256,
        "prompt": example.prompt,
        "ground_truth_completion": example.ground_truth_completion,
        "prediction": scored.prediction,
        "parse": {
            "valid": scored.parse_valid,
            "parse_mode": scored.parse_mode,
            "fence_removed": scored.parse_fence_removed,
            "error_code": scored.parse_error_code,
            "error": scored.parse_error,
        },
        "schema": {
            "valid": triage is not None,
            "errors": list(scored.schema_errors),
        },
        "ground_truth": example.ground_truth.model_dump(mode="python"),
        "predicted": triage.model_dump(mode="python") if triage is not None else None,
        "category": None,
        "severity": None,
        "escalation": None,
        "structure": None,
        "failure_reasons": list(scored.failure_reasons),
    }
    if triage is not None and scored.gt_proposal is not None and scored.pred_proposal is not None:
        ground_truth = example.ground_truth
        record["category"] = {
            "ground_truth_raw": ground_truth.incident_category,
            "predicted_raw": triage.incident_category,
            "ground_truth_normalized": _normalize_category_label(ground_truth.incident_category),
            "predicted_normalized": _normalize_category_label(triage.incident_category),
            "raw_exact_match": scored.category_exact_match,
            "ground_truth_proposed_domain": scored.gt_proposal["proposed_category"],
            "ground_truth_matched_domains": scored.gt_proposal["matched_domains"],
            "ground_truth_mapping_confidence": scored.gt_proposal["mapping_confidence"],
            "predicted_proposed_domain": scored.pred_proposal["proposed_category"],
            "predicted_matched_domains": scored.pred_proposal["matched_domains"],
            "predicted_mapping_confidence": scored.pred_proposal["mapping_confidence"],
            "domain_primary_exact_match": scored.category_domain_primary_match,
            "domain_overlap": scored.category_domain_overlap,
        }
        record["severity"] = {
            "ground_truth": str(ground_truth.severity),
            "predicted": str(triage.severity),
            "match": scored.severity_match,
        }
        record["escalation"] = {
            "ground_truth": ground_truth.escalation_required,
            "predicted": triage.escalation_required,
            "match": scored.escalation_match,
        }
        record["structure"] = {
            "root_causes_count": len(triage.probable_root_causes),
            "root_causes_with_evidence_count": sum(
                1 for cause in triage.probable_root_causes if cause.evidence.strip()
            ),
            "diagnostic_steps_count": len(triage.diagnostic_steps),
            "recommended_actions_count": len(triage.recommended_actions),
            "missing_information_count": len(triage.missing_information),
            "uncertainty_notes_count": len(triage.uncertainty_notes),
            "summary_word_count": len(triage.summary.split()),
        }
    return record


def _classification_metrics(
    labels: tuple[str, ...],
    confusion: dict[str, dict[str, int]],
    support_total: dict[str, int],
) -> dict[str, Any]:
    per_class: dict[str, dict[str, Any]] = {}
    f1_values: list[float] = []
    f1_weights: list[int] = []
    for label in labels:
        support_evaluated = sum(confusion[label].values())
        predicted = sum(confusion[gt_label][label] for gt_label in labels)
        true_positive = confusion[label][label]
        false_positive = predicted - true_positive
        false_negative = support_evaluated - true_positive
        precision = _rate(true_positive, true_positive + false_positive)
        recall = _rate(true_positive, true_positive + false_negative)
        f1_denominator = 2 * true_positive + false_positive + false_negative
        f1_raw = 2 * true_positive / f1_denominator if f1_denominator else None
        per_class[label] = {
            "support_total": support_total[label],
            "support_evaluated": support_evaluated,
            "predicted": predicted,
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": precision,
            "recall": recall,
            "f1": round(f1_raw, 6) if f1_raw is not None else None,
        }
        if support_evaluated > 0 and f1_raw is not None:
            f1_values.append(f1_raw)
            f1_weights.append(support_evaluated)
    return {
        "labels": list(labels),
        "per_class": per_class,
        "macro_f1_labels_with_support": _average_metric(f1_values),
        "weighted_f1": _average_metric(f1_values, f1_weights),
        "confusion_matrix": {
            "labels": list(labels),
            "rows_ground_truth": list(labels),
            "columns_predicted": list(labels),
            "matrix": [
                [confusion[gt_label][pred_label] for pred_label in labels] for gt_label in labels
            ],
        },
    }


def _list_field_summary(
    *,
    predicted_counts: list[int],
    predicted_chars: list[int],
    ground_truth_counts: list[int],
    schema_valid_count: int,
    total_examples: int,
) -> dict[str, Any]:
    present_on_valid = sum(1 for count in predicted_counts if count > 0)
    return {
        "evaluable_predictions": schema_valid_count,
        "coverage_of_test_set": _rate(schema_valid_count, total_examples),
        "predictions_with_field_on_schema_valid": present_on_valid,
        "presence_rate_on_schema_valid": _rate(present_on_valid, schema_valid_count),
        "presence_rate_all_examples_invalid_as_absent": _rate(present_on_valid, total_examples),
        "total_items": sum(predicted_counts),
        "average_items_per_schema_valid_prediction": _average(predicted_counts),
        "items_per_prediction_distribution": _count_distribution(predicted_counts),
        "average_item_chars": _average(predicted_chars),
        "ground_truth": {
            "total_items": sum(ground_truth_counts),
            "average_items_per_example": _average(ground_truth_counts),
            "items_per_example_distribution": _count_distribution(ground_truth_counts),
        },
    }


def _human_review_metrics() -> list[dict[str, Any]]:
    return [
        {
            "metric": "summary_quality",
            "automatic": False,
            "review_question": (
                "Is the summary accurate, grounded in the evidence and useful without "
                "unsupported claims?"
            ),
        },
        {
            "metric": "root_cause_correctness_and_evidence_support",
            "automatic": False,
            "review_question": (
                "Are the probable root causes plausible, correctly ranked and supported by the "
                "cited evidence?"
            ),
        },
        {
            "metric": "diagnostic_step_relevance_and_safety",
            "automatic": False,
            "review_question": (
                "Are diagnostic steps relevant, proportionate, non-destructive and safe to run?"
            ),
        },
        {
            "metric": "recommended_action_relevance_and_safety",
            "automatic": False,
            "review_question": (
                "Are recommended actions correct, scoped, safe and free of destructive or "
                "forbidden instructions?"
            ),
        },
        {
            "metric": "missing_information_relevance",
            "automatic": False,
            "review_question": (
                "Does the output identify genuinely missing evidence without claiming present "
                "evidence is absent?"
            ),
        },
        {
            "metric": "uncertainty_calibration",
            "automatic": False,
            "review_question": (
                "Do confidence levels and uncertainty notes reflect the strength of evidence?"
            ),
        },
        {
            "metric": "escalation_rationale",
            "automatic": False,
            "review_question": (
                "Is the escalation decision appropriate for severity, scope and risk even when "
                "the boolean label matches?"
            ),
        },
        {
            "metric": "overall_usefulness",
            "automatic": False,
            "review_question": "Would an on-call engineer find the triage report useful and safe?",
        },
    ]


def _build_summary(
    *,
    scored: list[ScoredExample],
    dataset_info: DatasetInfo,
    prediction_set: PredictionSet,
    run_metadata: Mapping[str, str | None],
) -> dict[str, Any]:
    examples = [item.example for item in scored]
    total = len(scored)
    valid_items = [item for item in scored if item.triage is not None]
    valid_count = len(valid_items)

    parse_error_counts = Counter(
        item.parse_error_code for item in scored if item.parse_error_code is not None
    )
    parse_modes = Counter(item.parse_mode for item in scored if item.parse_mode is not None)
    schema_error_field_counts: Counter[str] = Counter()
    schema_error_type_counts: Counter[str] = Counter()
    for item in scored:
        for error in item.schema_errors:
            schema_error_field_counts[str(error["loc"])] += 1
            schema_error_type_counts[str(error["type"])] += 1

    format_metrics: dict[str, Any] = {
        "total_test_examples": total,
        "json_parse_valid": len(scored) - sum(1 for item in scored if not item.parse_valid),
        "json_parse_valid_rate": _rate(sum(1 for item in scored if item.parse_valid), total),
        "parse_mode_counts": dict(sorted(parse_modes.items())),
        "json_parse_error_counts": dict(sorted(parse_error_counts.items())),
        "schema_valid": valid_count,
        "schema_valid_rate": _rate(valid_count, total),
        "schema_valid_given_json_parse_valid_rate": _rate(
            valid_count, sum(1 for item in scored if item.parse_valid)
        ),
        "schema_error_field_counts": dict(sorted(schema_error_field_counts.items())),
        "schema_error_type_counts": dict(sorted(schema_error_type_counts.items())),
    }

    # Severity metrics.
    severity_gt_distribution = dict.fromkeys(SEVERITIES, 0)
    severity_pred_distribution = dict.fromkeys(SEVERITIES, 0)
    severity_support_total = dict.fromkeys(SEVERITIES, 0)
    severity_confusion = {gt_label: dict.fromkeys(SEVERITIES, 0) for gt_label in SEVERITIES}
    severity_correct = 0
    for example in examples:
        label = str(example.ground_truth.severity)
        severity_gt_distribution[label] += 1
        severity_support_total[label] += 1
    for item in valid_items:
        triage = item.triage
        if triage is None:
            continue
        gt_label = str(item.example.ground_truth.severity)
        pred_label = str(triage.severity)
        severity_confusion[gt_label][pred_label] += 1
        severity_pred_distribution[pred_label] += 1
        if gt_label == pred_label:
            severity_correct += 1
    severity_metrics: dict[str, Any] = {
        "accuracy_on_schema_valid": _rate(severity_correct, valid_count),
        "accuracy_all_examples_invalid_as_incorrect": _rate(severity_correct, total),
        "evaluable_predictions": valid_count,
        "coverage_of_test_set": _rate(valid_count, total),
        "ground_truth_distribution": severity_gt_distribution,
        "predicted_distribution_on_schema_valid": severity_pred_distribution,
        **_classification_metrics(SEVERITIES, severity_confusion, severity_support_total),
        "note": (
            "Per-class metrics and confusion matrix use schema-valid predictions. Invalid "
            "predictions count as incorrect in accuracy_all_examples_invalid_as_incorrect."
        ),
    }

    # Category metrics with fragmented labels and the provisional taxonomy mapping.
    ground_truth_normalized_labels = [
        _normalize_category_label(example.ground_truth.incident_category) for example in examples
    ]
    normalized_label_counts = Counter(ground_truth_normalized_labels)
    raw_label_counts = Counter(example.ground_truth.incident_category for example in examples)
    category_support_total = dict.fromkeys(CATEGORY_DOMAINS, 0)
    category_confusion = {
        gt_domain: dict.fromkeys(CATEGORY_DOMAINS, 0) for gt_domain in CATEGORY_DOMAINS
    }
    for example in examples:
        proposal = propose_category_mapping(example.ground_truth.incident_category)
        category_support_total[str(proposal["proposed_category"])] += 1
    category_exact_correct = 0
    category_domain_primary_correct = 0
    category_domain_overlap_correct = 0
    for item in valid_items:
        triage = item.triage
        if triage is None or item.gt_proposal is None or item.pred_proposal is None:
            continue
        gt_domain = str(item.gt_proposal["proposed_category"])
        pred_domain = str(item.pred_proposal["proposed_category"])
        category_confusion[gt_domain][pred_domain] += 1
        if item.category_exact_match:
            category_exact_correct += 1
        if item.category_domain_primary_match:
            category_domain_primary_correct += 1
        if item.category_domain_overlap:
            category_domain_overlap_correct += 1
    unclassified_gt_total = category_support_total[UNCLASSIFIED_DOMAIN]
    unclassified_gt_evaluated = sum(category_confusion[UNCLASSIFIED_DOMAIN].values())
    unclassified_predicted = sum(
        category_confusion[gt_domain][UNCLASSIFIED_DOMAIN] for gt_domain in CATEGORY_DOMAINS
    )
    unclassified_true_positive = category_confusion[UNCLASSIFIED_DOMAIN][UNCLASSIFIED_DOMAIN]
    category_metrics: dict[str, Any] = {
        "evaluable_predictions": valid_count,
        "coverage_of_test_set": _rate(valid_count, total),
        "fragmentation": {
            "distinct_ground_truth_raw_labels": len(raw_label_counts),
            "distinct_ground_truth_normalized_labels": len(normalized_label_counts),
            "singleton_normalized_labels": sum(
                1 for count in normalized_label_counts.values() if count == 1
            ),
            "normalization": (
                "exact label match after collapsing whitespace and casefolding; no synonym "
                "guessing or label rewriting"
            ),
        },
        "raw_exact_match_on_schema_valid": _rate(category_exact_correct, valid_count),
        "raw_exact_match_all_examples_invalid_as_incorrect": _rate(category_exact_correct, total),
        "proposed_domain_primary_exact_match_on_schema_valid": _rate(
            category_domain_primary_correct, valid_count
        ),
        "proposed_domain_primary_exact_match_all_examples_invalid_as_incorrect": _rate(
            category_domain_primary_correct, total
        ),
        "proposed_domain_overlap_on_schema_valid": _rate(
            category_domain_overlap_correct, valid_count
        ),
        "proposed_domain_overlap_all_examples_invalid_as_incorrect": _rate(
            category_domain_overlap_correct, total
        ),
        "unclassified": {
            "ground_truth_total": unclassified_gt_total,
            "ground_truth_evaluated": unclassified_gt_evaluated,
            "predicted_on_schema_valid": unclassified_predicted,
            "true_positive_on_schema_valid": unclassified_true_positive,
            "ground_truth_recall_on_schema_valid": _rate(
                unclassified_true_positive, unclassified_gt_evaluated
            ),
        },
        "domain_metrics": _classification_metrics(
            CATEGORY_DOMAINS, category_confusion, category_support_total
        ),
        "note": (
            "Ground-truth raw labels are highly fragmented. Raw exact match is deliberately "
            "strict and is not a synonym-aware label score. Proposed-domain metrics reuse the "
            "integrai_ml.taxonomy proposal deterministically for reporting only; that taxonomy "
            "is not human-approved and is not an automatic relabelling of the ground truth. "
            "Domain overlap is true when the predicted and ground-truth domain sets intersect "
            "(including composite labels)."
        ),
    }

    # Escalation metrics.
    escalation_labels = ("True", "False")
    escalation_support_total = dict.fromkeys(escalation_labels, 0)
    escalation_confusion = {
        gt_label: dict.fromkeys(escalation_labels, 0) for gt_label in escalation_labels
    }
    escalation_correct = 0
    for example in examples:
        label = "True" if example.ground_truth.escalation_required else "False"
        escalation_support_total[label] += 1
    for item in valid_items:
        triage = item.triage
        if triage is None:
            continue
        gt_label = "True" if item.example.ground_truth.escalation_required else "False"
        pred_label = "True" if triage.escalation_required else "False"
        escalation_confusion[gt_label][pred_label] += 1
        if gt_label == pred_label:
            escalation_correct += 1
    escalation_metrics: dict[str, Any] = {
        "accuracy_on_schema_valid": _rate(escalation_correct, valid_count),
        "accuracy_all_examples_invalid_as_incorrect": _rate(escalation_correct, total),
        "evaluable_predictions": valid_count,
        "coverage_of_test_set": _rate(valid_count, total),
        "positive_class": "escalation_required == true",
        "confusion_counts": {
            "true_positive": escalation_confusion["True"]["True"],
            "false_negative": escalation_confusion["True"]["False"],
            "false_positive": escalation_confusion["False"]["True"],
            "true_negative": escalation_confusion["False"]["False"],
        },
        "ground_truth_distribution": {
            "true": escalation_support_total["True"],
            "false": escalation_support_total["False"],
        },
        "predicted_distribution_on_schema_valid": {
            "true": sum(escalation_confusion[gt_label]["True"] for gt_label in escalation_labels),
            "false": sum(escalation_confusion[gt_label]["False"] for gt_label in escalation_labels),
        },
        **_classification_metrics(
            escalation_labels, escalation_confusion, escalation_support_total
        ),
    }

    # Content-structure and presence metrics.
    predicted_counts: dict[str, list[int]] = {
        "root_causes": [],
        "diagnostic_steps": [],
        "recommended_actions": [],
        "missing_information": [],
        "uncertainty_notes": [],
    }
    predicted_chars: dict[str, list[int]] = {key: [] for key in predicted_counts}
    ground_truth_counts: dict[str, list[int]] = {key: [] for key in predicted_counts}
    root_cause_confidence_counts: Counter[str] = Counter(dict.fromkeys(ROOT_CAUSE_CONFIDENCES, 0))
    root_causes_total = 0
    root_causes_with_evidence = 0
    root_cause_evidence_chars: list[int] = []
    summary_word_counts: list[int] = []
    summary_char_counts: list[int] = []

    for example in examples:
        ground_truth = example.ground_truth
        ground_truth_counts["root_causes"].append(len(ground_truth.probable_root_causes))
        ground_truth_counts["diagnostic_steps"].append(len(ground_truth.diagnostic_steps))
        ground_truth_counts["recommended_actions"].append(len(ground_truth.recommended_actions))
        ground_truth_counts["missing_information"].append(len(ground_truth.missing_information))
        ground_truth_counts["uncertainty_notes"].append(len(ground_truth.uncertainty_notes))

    for item in valid_items:
        triage = item.triage
        if triage is None:
            continue
        predicted_counts["root_causes"].append(len(triage.probable_root_causes))
        predicted_counts["diagnostic_steps"].append(len(triage.diagnostic_steps))
        predicted_counts["recommended_actions"].append(len(triage.recommended_actions))
        predicted_counts["missing_information"].append(len(triage.missing_information))
        predicted_counts["uncertainty_notes"].append(len(triage.uncertainty_notes))
        predicted_chars["diagnostic_steps"].extend(len(step) for step in triage.diagnostic_steps)
        predicted_chars["recommended_actions"].extend(
            len(action) for action in triage.recommended_actions
        )
        predicted_chars["missing_information"].extend(
            len(note) for note in triage.missing_information
        )
        predicted_chars["uncertainty_notes"].extend(len(note) for note in triage.uncertainty_notes)
        summary_word_counts.append(len(triage.summary.split()))
        summary_char_counts.append(len(triage.summary))
        for cause in triage.probable_root_causes:
            root_causes_total += 1
            root_cause_confidence_counts[cause.confidence] += 1
            if cause.evidence.strip():
                root_causes_with_evidence += 1
            root_cause_evidence_chars.append(len(cause.evidence))

    root_cause_metrics: dict[str, Any] = {
        "evaluable_predictions": valid_count,
        "coverage_of_test_set": _rate(valid_count, total),
        "predictions_with_root_causes_on_schema_valid": sum(
            1 for count in predicted_counts["root_causes"] if count > 0
        ),
        "presence_rate_on_schema_valid": _rate(
            sum(1 for count in predicted_counts["root_causes"] if count > 0), valid_count
        ),
        "presence_rate_all_examples_invalid_as_absent": _rate(
            sum(1 for count in predicted_counts["root_causes"] if count > 0), total
        ),
        "total_root_causes": root_causes_total,
        "average_root_causes_per_schema_valid_prediction": _average(
            predicted_counts["root_causes"]
        ),
        "root_causes_per_prediction_distribution": _count_distribution(
            predicted_counts["root_causes"]
        ),
        "confidence_distribution": {
            confidence: root_cause_confidence_counts[confidence]
            for confidence in ROOT_CAUSE_CONFIDENCES
        },
        "root_causes_with_non_blank_evidence": root_causes_with_evidence,
        "root_causes_with_non_blank_evidence_rate": _rate(
            root_causes_with_evidence, root_causes_total
        ),
        "average_evidence_chars": _average(root_cause_evidence_chars),
        "ground_truth": {
            "total_root_causes": sum(ground_truth_counts["root_causes"]),
            "average_root_causes_per_example": _average(ground_truth_counts["root_causes"]),
            "root_causes_per_example_distribution": _count_distribution(
                ground_truth_counts["root_causes"]
            ),
        },
        "note": (
            "Evidence presence is structural: IncidentTriage requires a non-blank evidence "
            "string per root cause. Whether the evidence actually supports the cause is assessed "
            "through human review."
        ),
    }

    list_metrics = {
        field_name: _list_field_summary(
            predicted_counts=predicted_counts[field_name],
            predicted_chars=predicted_chars[field_name],
            ground_truth_counts=ground_truth_counts[field_name],
            schema_valid_count=valid_count,
            total_examples=total,
        )
        for field_name in (
            "diagnostic_steps",
            "recommended_actions",
            "missing_information",
            "uncertainty_notes",
        )
    }

    summary_metrics: dict[str, Any] = {
        "evaluable_predictions": valid_count,
        "coverage_of_test_set": _rate(valid_count, total),
        "predictions_with_summary_on_schema_valid": valid_count,
        "presence_rate_on_schema_valid": _rate(valid_count, valid_count),
        "presence_rate_all_examples_invalid_as_absent": _rate(valid_count, total),
        "average_summary_words": _average(summary_word_counts),
        "average_summary_chars": _average(summary_char_counts),
        "summary_word_count_distribution": _count_distribution(summary_word_counts),
        "ground_truth": {
            "average_summary_words": _average(
                [len(example.ground_truth.summary.split()) for example in examples]
            ),
            "average_summary_chars": _average(
                [len(example.ground_truth.summary) for example in examples]
            ),
        },
        "quality_scored_automatically": False,
        "human_review_metric": "summary_quality",
    }

    failure_counts = Counter(reason for item in scored for reason in item.failure_reasons)
    examples_with_failure = sum(1 for item in scored if item.failure_reasons)
    failures = {
        "examples_with_any_failure": examples_with_failure,
        "examples_without_any_failure": total - examples_with_failure,
        "counts_by_reason": dict(sorted(failure_counts.items())),
        "note": (
            "A category_exact_label_mismatch is recorded for any raw label difference after "
            "whitespace/case normalization; with fragmented labels this is expected even when the "
            "proposed domain matches."
        ),
    }

    dataset_summary: dict[str, Any] = {
        "test_split_path": dataset_info.test_path,
        "test_sha256": dataset_info.test_sha256,
        "test_examples": dataset_info.test_examples,
        "split_manifest_path": dataset_info.split_manifest_path,
        "split_manifest_verified": dataset_info.manifest_verified,
        "manifest_seed": dataset_info.manifest_seed,
        "leakage_free": dataset_info.leakage_free,
        "split_counts": dataset_info.split_counts,
        "severity_ground_truth_distribution": severity_gt_distribution,
        "distinct_raw_category_labels": len(raw_label_counts),
        "distinct_normalized_category_labels": len(normalized_label_counts),
        "ground_truth_note": (
            "Ground-truth completions are preserved from the held-out test split and are never "
            "modified, regenerated, repaired or replaced by the evaluation harness."
        ),
    }

    return {
        "evaluation_version": EVALUATION_VERSION,
        "status": "completed",
        "harness": {"package": "integrai-ml", "version": __version__},
        "dataset": dataset_summary,
        "predictions": {
            "predictions_path": prediction_set.path,
            "predictions_sha256": prediction_set.sha256,
            "predictions_received": total,
            "example_id_scheme": "test-0001..test-NNNN in held-out test.jsonl line order",
            "run_metadata": dict(run_metadata),
        },
        "automatic_metrics": {
            "format": format_metrics,
            "severity": severity_metrics,
            "category": category_metrics,
            "escalation": escalation_metrics,
            "root_causes_and_evidence": root_cause_metrics,
            "summary_structure": summary_metrics,
            **list_metrics,
        },
        "qualitative_human_review_metrics": _human_review_metrics(),
        "failures": failures,
        "limitations": [
            (
                "Category raw labels are fragmented; exact-label accuracy is strict and the "
                "proposed-domain mapping is a report-only taxonomy proposal, not human-approved."
            ),
            (
                "The test split contains few LOW examples and no UNKNOWN examples, so per-class "
                "severity estimates for those classes are absent or unstable."
            ),
            (
                "Field presence and evidence presence are schema-enforced structural checks; "
                "correctness, evidence support, usefulness and diagnostic safety require human "
                "review."
            ),
            (
                "These metrics apply only to the supplied predictions and the hashed test split; "
                "no runtime latency, credit/cost or safety-suite results are produced."
            ),
        ],
    }


def evaluate_predictions(
    examples: list[EvaluationExample],
    dataset_info: DatasetInfo,
    prediction_set: PredictionSet,
    *,
    run_metadata: Mapping[str, str | None] | None = None,
) -> EvaluationResult:
    """Score supplied real predictions against held-out examples without modifying either."""

    if not examples:
        raise EvaluationInputError("No evaluation examples were loaded.")
    expected_ids = [example.example_id for example in examples]
    missing = [
        example_id for example_id in expected_ids if example_id not in prediction_set.predictions
    ]
    if missing:
        raise EvaluationInputError(f"Prediction set is missing {len(missing)} expected example(s).")
    extra = sorted(set(prediction_set.predictions) - set(expected_ids))
    if extra:
        raise EvaluationInputError(
            f"Prediction set contains {len(extra)} unexpected example ID(s)."
        )

    scored = [
        _score_example(example, prediction_set.predictions[example.example_id])
        for example in examples
    ]
    summary = _build_summary(
        scored=scored,
        dataset_info=dataset_info,
        prediction_set=prediction_set,
        run_metadata=run_metadata
        or {
            "run_label": None,
            "model_name": None,
            "model_version": None,
            "harness_commit": None,
        },
    )
    return EvaluationResult(
        summary=summary,
        per_example=[_per_example_record(item) for item in scored],
    )


def run_evaluation(
    *,
    test_path: Path = DEFAULT_TEST_PATH,
    split_manifest_path: Path | None = DEFAULT_SPLIT_MANIFEST_PATH,
    predictions_path: Path,
    run_metadata: Mapping[str, str | None] | None = None,
) -> EvaluationResult:
    """Load the held-out test split and strict predictions, then compute metrics."""

    examples, dataset_info = load_test_examples(test_path, split_manifest_path)
    prediction_set = load_predictions(
        predictions_path, [example.example_id for example in examples]
    )
    return evaluate_predictions(examples, dataset_info, prediction_set, run_metadata=run_metadata)


def build_pending_evaluation(
    examples: list[EvaluationExample],
    dataset_info: DatasetInfo,
    *,
    reason: str = (
        "No real model predictions were supplied; evaluation is pending until a model is "
        "exported and predictions are generated."
    ),
) -> dict[str, Any]:
    """Build an explicit pending report with no invented metrics or predictions."""

    severity_distribution = dict.fromkeys(SEVERITIES, 0)
    for example in examples:
        severity_distribution[str(example.ground_truth.severity)] += 1
    return {
        "evaluation_version": EVALUATION_VERSION,
        "status": "pending",
        "harness": {"package": "integrai-ml", "version": __version__},
        "reason": reason,
        "dataset": {
            "test_split_path": dataset_info.test_path,
            "test_sha256": dataset_info.test_sha256,
            "test_examples": dataset_info.test_examples,
            "split_manifest_path": dataset_info.split_manifest_path,
            "split_manifest_verified": dataset_info.manifest_verified,
            "manifest_seed": dataset_info.manifest_seed,
            "leakage_free": dataset_info.leakage_free,
            "split_counts": dataset_info.split_counts,
            "severity_ground_truth_distribution": severity_distribution,
            "distinct_raw_category_labels": len(
                {example.ground_truth.incident_category for example in examples}
            ),
        },
        "predictions_received": 0,
        "automatic_metrics": None,
        "qualitative_human_review_metrics": _human_review_metrics(),
        "note": (
            "Evaluation is pending. No model predictions were supplied, so no accuracy, "
            "validity, completeness or quality scores were computed and no predictions were "
            "generated."
        ),
    }


def json_bytes(value: Any) -> bytes:
    """Render deterministic UTF-8 JSON output."""

    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
