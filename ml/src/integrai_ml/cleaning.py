"""Deterministic audit, cleaning, validation and quarantine routing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from integrai_ml.parsing import (
    CompletionParseError,
    canonical_json_text,
    normalize_text_whitespace,
    parse_completion,
    strict_json_loads,
)
from integrai_ml.schema import (
    SEVERITY_SET,
    TRIAGE_FIELD_SET,
    TRIAGE_FIELDS,
    IncidentTriage,
    is_policy_verdict_record,
)

REQUIRED_SOURCE_FIELDS: tuple[str, str] = ("enhanced_prompt", "enhanced_completion")


@dataclass(frozen=True)
class TriageRecord:
    """A validated triage example plus separate audit metadata for splitting/reporting."""

    source_record_number: int
    prompt: str
    completion_text: str
    severity: str
    category: str
    example: dict[str, Any]
    manifest: dict[str, Any]


@dataclass(frozen=True)
class PreparedDataset:
    """All deterministic outputs produced from the raw JSONL bytes."""

    raw_sha256: str
    raw_size_bytes: int
    raw_line_count: int
    triage_records: list[TriageRecord]
    triage_examples: list[dict[str, Any]]
    unrelated_policy_examples: list[dict[str, Any]]
    quarantined_entries: list[dict[str, Any]]
    validation_failure_entries: list[dict[str, Any]]
    manifest_records: list[dict[str, Any]]
    counts: dict[str, int]
    review_flag_counts: dict[str, int]
    duplicate_summary: dict[str, Any]


def sha256_text(value: str) -> str:
    """Return the SHA-256 hex digest of a UTF-8 string."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _base_manifest(source_record_number: int, raw_line: str) -> dict[str, Any]:
    return {
        "source_record_number": source_record_number,
        "record_sha256": sha256_text(raw_line),
        "raw_prompt_sha256": None,
        "raw_completion_sha256": None,
        "cleaned_prompt_sha256": None,
        "cleaned_completion_sha256": None,
        "disposition": None,
        "reason_code": None,
        "reason": None,
        "completion_form": None,
        "parse_mode": None,
        "fence_removed": False,
        "prompt_whitespace_normalized": False,
        "completion_canonicalized": False,
        "extra_top_level_fields": [],
        "review_flags": [],
        "requires_manual_review": False,
    }


def _validation_error_summary(error: ValidationError) -> tuple[str, list[dict[str, Any]]]:
    details = error.errors(include_url=False, include_context=False, include_input=False)
    serialisable = [
        {"loc": [str(part) for part in detail["loc"]], "msg": detail["msg"], "type": detail["type"]}
        for detail in details
    ]
    summary = "; ".join(f"{'/'.join(item['loc'])}: {item['msg']}" for item in serialisable)
    return summary, serialisable


def _completion_review_flags(payload: dict[str, Any]) -> list[str]:
    flags: list[str] = []
    extra_fields = sorted(set(payload) - TRIAGE_FIELD_SET)
    if extra_fields:
        flags.append("extra_top_level_fields")
    if payload.get("severity") == "UNKNOWN":
        flags.append("unknown_severity")
    if "severity" in payload and payload.get("severity") not in SEVERITY_SET:
        flags.append("unexpected_severity_value")
    return flags


def _has_unusual_whitespace(payload: dict[str, Any]) -> bool:
    """Detect leading/trailing whitespace in semantic string fields without modifying them."""

    for key, value in payload.items():
        if key in {"severity", "escalation_required"}:
            continue
        values: list[Any]
        if isinstance(value, str):
            values = [value]
        elif isinstance(value, list):
            values = value
        else:
            continue
        for item in values:
            if isinstance(item, str) and (item != item.strip() or item == ""):
                return True
            if isinstance(item, dict):
                for nested in item.values():
                    if isinstance(nested, str) and (nested != nested.strip() or nested == ""):
                        return True
    return False


def _quarantine_entry(
    source_record_number: int,
    reason_code: str,
    reason: str,
    *,
    prompt: str | None,
    completion: str | None,
    raw_line: str | None,
    completion_form: str | None,
) -> dict[str, Any]:
    return {
        "source_record_number": source_record_number,
        "reason_code": reason_code,
        "reason": reason,
        "completion_form": completion_form,
        "enhanced_prompt": prompt,
        "enhanced_completion": completion,
        "raw_line": raw_line,
    }


def _duplicate_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    prompt_groups: dict[str, list[int]] = {}
    completion_groups: dict[str, list[int]] = {}
    for record in records:
        prompt = str(record["enhanced_prompt"])
        completion = str(record["enhanced_completion"])
        prompt_groups.setdefault(prompt, []).append(int(record["_line"]))
        completion_groups.setdefault(completion, []).append(int(record["_line"]))
    duplicate_prompt_groups = [lines for lines in prompt_groups.values() if len(lines) > 1]
    duplicate_completion_groups = [lines for lines in completion_groups.values() if len(lines) > 1]
    return {
        "exact_duplicate_prompt_group_count": len(duplicate_prompt_groups),
        "exact_duplicate_prompt_extra_record_count": sum(
            len(lines) - 1 for lines in duplicate_prompt_groups
        ),
        "exact_duplicate_prompt_groups": duplicate_prompt_groups,
        "exact_duplicate_completion_group_count": len(duplicate_completion_groups),
        "exact_duplicate_completion_extra_record_count": sum(
            len(lines) - 1 for lines in duplicate_completion_groups
        ),
        "exact_duplicate_completion_groups": duplicate_completion_groups,
    }


def prepare_dataset(raw_bytes: bytes) -> PreparedDataset:
    """Audit and clean raw JSONL bytes without altering or silently dropping records."""

    raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    text = raw_bytes.decode("utf-8")
    lines = text.splitlines()

    manifest_records: list[dict[str, Any]] = []
    triage_records: list[TriageRecord] = []
    triage_examples: list[dict[str, Any]] = []
    unrelated_policy_examples: list[dict[str, Any]] = []
    quarantined_entries: list[dict[str, Any]] = []
    validation_failure_entries: list[dict[str, Any]] = []

    # Internal copy used only to calculate exact-duplicate summary from validated examples.
    duplicate_candidates: list[dict[str, Any]] = []

    for line_number, raw_line in enumerate(lines, start=1):
        manifest = _base_manifest(line_number, raw_line)
        manifest_records.append(manifest)

        if not raw_line.strip():
            reason = "Line is empty and cannot be processed as a JSONL record."
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "empty_jsonl_line",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "empty_jsonl_line",
                    reason,
                    prompt=None,
                    completion=None,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        try:
            raw_record = strict_json_loads(raw_line)
        except (ValueError, TypeError) as error:
            reason = f"Line is not valid JSON: {error}. Record was not repaired or discarded."
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "invalid_jsonl_line",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "invalid_jsonl_line",
                    reason,
                    prompt=None,
                    completion=None,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        if not isinstance(raw_record, dict):
            reason = (
                f"JSONL line must contain a JSON object, found {type(raw_record).__name__}. "
                "Record was not repaired or discarded."
            )
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "jsonl_record_not_object",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "jsonl_record_not_object",
                    reason,
                    prompt=None,
                    completion=None,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        raw_prompt = raw_record.get("enhanced_prompt")
        raw_completion = raw_record.get("enhanced_completion")
        prompt_is_text = isinstance(raw_prompt, str)
        completion_is_text = isinstance(raw_completion, str)
        if isinstance(raw_prompt, str):
            manifest["raw_prompt_sha256"] = sha256_text(raw_prompt)
        if isinstance(raw_completion, str):
            manifest["raw_completion_sha256"] = sha256_text(raw_completion)

        missing_fields = [field for field in REQUIRED_SOURCE_FIELDS if field not in raw_record]
        if missing_fields:
            reason = f"Missing required source field(s): {', '.join(missing_fields)}."
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "missing_required_source_field",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "missing_required_source_field",
                    reason,
                    prompt=raw_prompt if prompt_is_text else None,
                    completion=raw_completion if completion_is_text else None,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        invalid_fields = [
            field for field in REQUIRED_SOURCE_FIELDS if not isinstance(raw_record[field], str)
        ]
        if invalid_fields:
            reason = f"Required source field(s) must be strings: {', '.join(invalid_fields)}."
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "invalid_source_field_type",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "invalid_source_field_type",
                    reason,
                    prompt=raw_prompt if prompt_is_text else None,
                    completion=raw_completion if completion_is_text else None,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        prompt_text = raw_prompt if isinstance(raw_prompt, str) else ""
        completion_text = raw_completion if isinstance(raw_completion, str) else ""

        empty_fields = [field for field in REQUIRED_SOURCE_FIELDS if not raw_record[field].strip()]
        if empty_fields:
            reason = f"Required source field(s) are empty: {', '.join(empty_fields)}."
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": "empty_required_source_field",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    "empty_required_source_field",
                    reason,
                    prompt=prompt_text,
                    completion=completion_text,
                    raw_line=raw_line,
                    completion_form=None,
                )
            )
            continue

        normalized_prompt = normalize_text_whitespace(prompt_text)
        prompt_normalized = normalized_prompt != prompt_text

        try:
            parsed_completion = parse_completion(completion_text)
        except CompletionParseError as error:
            display_prompt = normalized_prompt if prompt_normalized else prompt_text
            manifest.update(
                {
                    "disposition": "quarantined",
                    "reason_code": error.code,
                    "reason": error.message,
                    "completion_form": error.completion_form,
                    "prompt_whitespace_normalized": prompt_normalized,
                    "cleaned_prompt_sha256": sha256_text(display_prompt),
                    "requires_manual_review": True,
                }
            )
            quarantined_entries.append(
                _quarantine_entry(
                    line_number,
                    error.code,
                    error.message,
                    prompt=prompt_text,
                    completion=completion_text,
                    raw_line=None,
                    completion_form=error.completion_form,
                )
            )
            continue

        payload = parsed_completion.payload
        canonical_completion = canonical_json_text(payload)
        completion_canonicalized = (
            canonical_completion
            != completion_text.replace("\r\n", "\n").replace("\r", "\n").strip()
        )
        canonical_completion_sha = sha256_text(canonical_completion)
        manifest.update(
            {
                "completion_form": parsed_completion.completion_form,
                "parse_mode": parsed_completion.parse_mode,
                "fence_removed": parsed_completion.fence_removed,
                "prompt_whitespace_normalized": prompt_normalized,
                "completion_canonicalized": completion_canonicalized,
                "cleaned_prompt_sha256": sha256_text(normalized_prompt),
                "cleaned_completion_sha256": canonical_completion_sha,
            }
        )

        payload_keys = set(payload)
        has_all_triage_keys = TRIAGE_FIELD_SET.issubset(payload_keys)
        has_any_triage_key = bool(TRIAGE_FIELD_SET & payload_keys)

        if has_all_triage_keys:
            try:
                validated = IncidentTriage.model_validate(payload)
            except ValidationError as error:
                summary, details = _validation_error_summary(error)
                reason = f"Parsed JSON object failed incident-triage schema validation: {summary}."
                manifest.update(
                    {
                        "disposition": "validation_failed",
                        "reason_code": "schema_validation_failed",
                        "reason": reason,
                        "requires_manual_review": True,
                    }
                )
                validation_failure_entries.append(
                    {
                        "source_record_number": line_number,
                        "reason_code": "schema_validation_failed",
                        "reason": reason,
                        "completion_form": parsed_completion.completion_form,
                        "parse_mode": parsed_completion.parse_mode,
                        "validation_errors": details,
                        "enhanced_prompt": prompt_text,
                        "enhanced_completion": completion_text,
                        "parsed_completion": payload,
                    }
                )
                continue

            # Keep the original parsed object (including unknown extra keys) for the
            # canonical completion; Pydantic validation does not rewrite the data.
            validated_payload = validated.model_dump(mode="python")
            extra_fields = sorted(payload_keys - TRIAGE_FIELD_SET)
            flags = _completion_review_flags(payload)
            if _has_unusual_whitespace(payload):
                flags.append("unusual_whitespace_in_semantic_field")
            example: dict[str, Any] = {
                "enhanced_prompt": normalized_prompt,
                "enhanced_completion": canonical_completion,
            }
            for key in sorted(raw_record.keys() - set(REQUIRED_SOURCE_FIELDS)):
                example[key] = raw_record[key]

            manifest.update(
                {
                    "disposition": "validated_triage",
                    "extra_top_level_fields": extra_fields,
                    "review_flags": flags,
                    "requires_manual_review": bool(flags),
                }
            )
            triage_record = TriageRecord(
                source_record_number=line_number,
                prompt=normalized_prompt,
                completion_text=canonical_completion,
                severity=str(validated_payload["severity"]),
                category=str(validated_payload["incident_category"]),
                example=example,
                manifest=manifest,
            )
            triage_records.append(triage_record)
            triage_examples.append(example)
            duplicate_candidates.append(
                {
                    "_line": line_number,
                    "enhanced_prompt": normalized_prompt,
                    "enhanced_completion": canonical_completion,
                }
            )
            continue

        if not has_any_triage_key and is_policy_verdict_record(payload):
            reason = (
                "Unrelated policy-verdict schema separated from triage data; "
                f"keys: {', '.join(sorted(payload.keys()))}."
            )
            manifest.update(
                {
                    "disposition": "unrelated_policy",
                    "reason_code": "unrelated_policy_schema",
                    "reason": reason,
                    "extra_top_level_fields": sorted(payload_keys),
                    "review_flags": ["unrelated_policy_schema"],
                }
            )
            example = {
                "enhanced_prompt": normalized_prompt,
                "enhanced_completion": canonical_completion,
            }
            unrelated_policy_examples.append(example)
            continue

        if has_any_triage_key:
            missing_target_fields = [field for field in TRIAGE_FIELDS if field not in payload_keys]
            reason = (
                "Parsed JSON object contains some incident-triage fields but is missing required "
                f"field(s): {', '.join(missing_target_fields)}."
            )
            manifest.update(
                {
                    "disposition": "validation_failed",
                    "reason_code": "missing_target_fields",
                    "reason": reason,
                    "requires_manual_review": True,
                }
            )
            validation_failure_entries.append(
                {
                    "source_record_number": line_number,
                    "reason_code": "missing_target_fields",
                    "reason": reason,
                    "completion_form": parsed_completion.completion_form,
                    "parse_mode": parsed_completion.parse_mode,
                    "validation_errors": [],
                    "enhanced_prompt": prompt_text,
                    "enhanced_completion": completion_text,
                    "parsed_completion": payload,
                }
            )
            continue

        reason = (
            "Parsed JSON object matches neither the incident-triage schema nor the known "
            f"unrelated policy-verdict schema; keys: {', '.join(sorted(payload.keys()))}."
        )
        manifest.update(
            {
                "disposition": "validation_failed",
                "reason_code": "unrelated_or_unrecognized_schema",
                "reason": reason,
                "requires_manual_review": True,
            }
        )
        validation_failure_entries.append(
            {
                "source_record_number": line_number,
                "reason_code": "unrelated_or_unrecognized_schema",
                "reason": reason,
                "completion_form": parsed_completion.completion_form,
                "parse_mode": parsed_completion.parse_mode,
                "validation_errors": [],
                "enhanced_prompt": prompt_text,
                "enhanced_completion": completion_text,
                "parsed_completion": payload,
            }
        )

    dispositions = [str(record["disposition"]) for record in manifest_records]
    counts = {
        "source_records": len(manifest_records),
        "validated_triage": dispositions.count("validated_triage"),
        "unrelated_policy": dispositions.count("unrelated_policy"),
        "quarantined": dispositions.count("quarantined"),
        "validation_failed": dispositions.count("validation_failed"),
    }

    review_flag_counts: dict[str, int] = {}
    for record in manifest_records:
        for flag in record["review_flags"]:
            review_flag_counts[flag] = review_flag_counts.get(flag, 0) + 1

    return PreparedDataset(
        raw_sha256=raw_sha256,
        raw_size_bytes=len(raw_bytes),
        raw_line_count=len(lines),
        triage_records=triage_records,
        triage_examples=triage_examples,
        unrelated_policy_examples=unrelated_policy_examples,
        quarantined_entries=quarantined_entries,
        validation_failure_entries=validation_failure_entries,
        manifest_records=manifest_records,
        counts=counts,
        review_flag_counts=dict(sorted(review_flag_counts.items())),
        duplicate_summary=_duplicate_summary(duplicate_candidates),
    )
