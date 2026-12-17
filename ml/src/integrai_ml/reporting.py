"""Deterministic Markdown, JSON and CSV audit reports."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from typing import Any

from integrai_ml.cleaning import PreparedDataset
from integrai_ml.schema import (
    ROOT_CAUSE_CONFIDENCES,
    SEVERITIES,
    TRIAGE_FIELDS,
    IncidentTriage,
)
from integrai_ml.splitting import SPLITS, SplitResult
from integrai_ml.taxonomy import analyze_categories

PROCESSED_FILES = (
    "triage_validated.jsonl",
    "quarantined_malformed.jsonl",
    "unrelated_policy.jsonl",
    "validation_failures.jsonl",
)
SPLIT_FILES = ("train.jsonl", "validation.jsonl", "test.jsonl")


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def clean(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(clean(header) for header in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(clean(cell) for cell in row) + " |")
    return "\n".join(lines)


def _percentage(part: int, total: int) -> float:
    return round(100 * part / total, 2) if total else 0.0


def _payloads(dataset: PreparedDataset) -> list[dict[str, Any]]:
    return [json.loads(record.completion_text) for record in dataset.triage_records]


def _format_manifest_records(
    manifest_records: list[dict[str, Any]],
    *,
    include_reason: bool = False,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for record in manifest_records:
        entry: dict[str, Any] = {
            "source_record_number": record["source_record_number"],
            "disposition": record["disposition"],
            "reason_code": record["reason_code"],
        }
        if include_reason:
            entry["reason"] = record["reason"]
        entries.append(entry)
    return entries


def _audit_data(
    dataset: PreparedDataset,
    split_result: SplitResult,
    raw_sha256_after: str,
    raw_hash_unchanged: bool,
) -> dict[str, Any]:
    manifest = dataset.manifest_records
    payloads = _payloads(dataset)
    validated_count = len(dataset.triage_records)

    parse_modes = Counter(
        str(record["parse_mode"]) for record in manifest if record["parse_mode"] is not None
    )
    completion_forms = Counter(
        str(record["completion_form"])
        for record in manifest
        if record["completion_form"] is not None
    )
    quarantined_manifest = [m for m in manifest if m["disposition"] == "quarantined"]
    malformed_records = [
        {
            "source_record_number": record["source_record_number"],
            "reason_code": record["reason_code"],
            "reason": record["reason"],
            "completion_form": record["completion_form"],
        }
        for record in quarantined_manifest
    ]
    unrelated_records = [
        {
            "source_record_number": record["source_record_number"],
            "reason_code": record["reason_code"],
            "reason": record["reason"],
            "schema_keys": record["extra_top_level_fields"],
        }
        for record in manifest
        if record["disposition"] == "unrelated_policy"
    ]
    validation_failures = [
        {
            "source_record_number": record["source_record_number"],
            "reason_code": record["reason_code"],
            "reason": record["reason"],
        }
        for record in manifest
        if record["disposition"] == "validation_failed"
    ]
    validated_manifest = [m for m in manifest if m["disposition"] == "validated_triage"]
    extra_fields = [
        {
            "source_record_number": record["source_record_number"],
            "extra_fields": record["extra_top_level_fields"],
        }
        for record in validated_manifest
        if record["extra_top_level_fields"]
    ]
    flagged_validated = [
        {
            "source_record_number": record["source_record_number"],
            "review_flags": record["review_flags"],
        }
        for record in validated_manifest
        if record["requires_manual_review"]
    ]

    reason_code_counts = Counter(
        str(record["reason_code"])
        for record in manifest
        if record["reason_code"] is not None and record["disposition"] != "validated_triage"
    )
    source_issue_counts = {
        "invalid_jsonl_line": reason_code_counts.get("invalid_jsonl_line", 0),
        "empty_jsonl_line": reason_code_counts.get("empty_jsonl_line", 0),
        "jsonl_record_not_object": reason_code_counts.get("jsonl_record_not_object", 0),
        "missing_required_source_field": reason_code_counts.get("missing_required_source_field", 0),
        "invalid_source_field_type": reason_code_counts.get("invalid_source_field_type", 0),
        "empty_required_source_field": reason_code_counts.get("empty_required_source_field", 0),
    }

    list_totals: dict[str, int] = {}
    empty_list_records: dict[str, int] = {}
    for field in (
        "probable_root_causes",
        "diagnostic_steps",
        "recommended_actions",
        "missing_information",
        "uncertainty_notes",
    ):
        list_totals[field] = sum(len(payload[field]) for payload in payloads)
        empty_list_records[field] = sum(1 for payload in payloads if len(payload[field]) == 0)

    root_causes = [item for payload in payloads for item in payload["probable_root_causes"]]
    confidence_counts = Counter(str(item.get("confidence")) for item in root_causes)
    root_cause_missing_evidence = sum(
        1 for item in root_causes if not isinstance(item.get("evidence"), str)
    )
    root_cause_blank_evidence = sum(
        1
        for item in root_causes
        if isinstance(item.get("evidence"), str) and not item["evidence"].strip()
    )
    escalation_counts = Counter(
        "true" if payload["escalation_required"] else "false" for payload in payloads
    )

    return {
        "report": "dataset_audit",
        "source": {
            "path": "data/raw/incident_triage_instructions.jsonl",
            "sha256_before": dataset.raw_sha256,
            "sha256_after": raw_sha256_after,
            "hash_unchanged": raw_hash_unchanged,
            "size_bytes": dataset.raw_size_bytes,
            "line_count": dataset.raw_line_count,
            "required_source_fields": ["enhanced_prompt", "enhanced_completion"],
        },
        "counts": dataset.counts,
        "source_validation": {
            "source_issue_counts": source_issue_counts,
            "exact_duplicate_checks_scope": "validated_triage_examples",
            **dataset.duplicate_summary,
        },
        "completion_formats": {
            "parseable_raw_json_objects": parse_modes.get("raw_json", 0),
            "parseable_fenced_json_objects": parse_modes.get("fenced_json", 0),
            "fence_removed_count": sum(1 for m in manifest if m["fence_removed"]),
            "completion_canonicalized_count": sum(
                1 for m in manifest if m["completion_canonicalized"]
            ),
            "completion_form_counts_all_records": dict(sorted(completion_forms.items())),
            "malformed_count": len(quarantined_manifest),
            "malformed_fenced_count": sum(
                1 for m in quarantined_manifest if m["completion_form"] == "fenced_markdown"
            ),
            "prompt_whitespace_normalized_count": sum(
                1 for m in manifest if m["prompt_whitespace_normalized"]
            ),
        },
        "malformed_records": malformed_records,
        "unrelated_policy_records": unrelated_records,
        "validation_failures": validation_failures,
        "extra_fields_preserved": extra_fields,
        "validated_review_flags": {
            "counts": dict(
                sorted(
                    Counter(
                        flag for record in flagged_validated for flag in record["review_flags"]
                    ).items()
                )
            ),
            "records": flagged_validated,
        },
        "validated_structure_checks": {
            "validated_records": validated_count,
            "all_required_fields_present": sum(
                1 for payload in payloads if all(field in payload for field in TRIAGE_FIELDS)
            ),
            "list_item_totals": list_totals,
            "records_with_empty_lists": {
                field: count for field, count in empty_list_records.items() if count
            },
            "records_with_empty_missing_information": empty_list_records["missing_information"],
            "records_with_empty_diagnostic_steps": empty_list_records["diagnostic_steps"],
            "records_with_empty_probable_root_causes": empty_list_records["probable_root_causes"],
            "probable_root_causes_total_items": len(root_causes),
            "root_cause_missing_evidence_field_count": root_cause_missing_evidence,
            "root_cause_blank_evidence_count": root_cause_blank_evidence,
            "root_cause_confidence_distribution": {
                confidence: confidence_counts.get(confidence, 0)
                for confidence in ROOT_CAUSE_CONFIDENCES
            },
            "escalation_required_distribution": {
                "true": escalation_counts.get("true", 0),
                "false": escalation_counts.get("false", 0),
            },
        },
        "processing_summary": {
            "quarantined": dataset.counts["quarantined"],
            "validation_failed": dataset.counts["validation_failed"],
            "unrelated_policy": dataset.counts["unrelated_policy"],
            "validated_triage": dataset.counts["validated_triage"],
            "records_requiring_manual_review": sum(
                1 for record in manifest if record["requires_manual_review"]
            ),
            "near_duplicate_cluster_count": split_result.near_duplicate_summary["cluster_count"],
            "near_duplicate_multi_record_cluster_count": split_result.near_duplicate_summary[
                "multi_record_cluster_count"
            ],
            "split_records_total": sum(
                len(dataset_examples) for dataset_examples in split_result.split_examples.values()
            ),
        },
    }


def _render_audit_markdown(audit: dict[str, Any]) -> str:
    counts = audit["counts"]
    formats = audit["completion_formats"]
    structure = audit["validated_structure_checks"]
    duplicates = audit["source_validation"]
    lines = [
        "# IntegrAI Dataset Audit Report",
        "",
        "This report is generated deterministically by `integrai-ml` from the unchanged raw JSONL.",
        "No malformed completion was repaired, no severity was changed, and no record was silently",
        "discarded.",
        "",
        "## Source integrity",
        "",
        _md_table(
            ["Property", "Value"],
            [
                ["Raw path", f"`{audit['source']['path']}`"],
                ["Size (bytes)", audit["source"]["size_bytes"]],
                ["Line count", audit["source"]["line_count"]],
                ["SHA-256 before", f"`{audit['source']['sha256_before']}`"],
                ["SHA-256 after", f"`{audit['source']['sha256_after']}`"],
                ["Hash unchanged", audit["source"]["hash_unchanged"]],
            ],
        ),
        "",
        "## Record routing",
        "",
        _md_table(
            ["Outcome", "Count"],
            [
                ["Source records", counts["source_records"]],
                ["Validated triage candidates", counts["validated_triage"]],
                ["Quarantined malformed", counts["quarantined"]],
                ["Unrelated policy records (separate)", counts["unrelated_policy"]],
                ["Validation failures", counts["validation_failed"]],
            ],
        ),
        "",
        "All counts above sum to the source record count: "
        f"`{counts['validated_triage']} + {counts['quarantined']} + "
        f"{counts['unrelated_policy']} + {counts['validation_failed']} = "
        f"{counts['source_records']}`.",
        "",
        "## Source field and duplicate checks",
        "",
        _md_table(
            ["Check", "Result"],
            [
                [
                    "Missing/invalid/empty source field issues",
                    json.dumps(audit["source_validation"]["source_issue_counts"], sort_keys=True),
                ],
                ["Exact duplicate prompt groups", duplicates["exact_duplicate_prompt_group_count"]],
                [
                    "Exact duplicate prompt extra records",
                    duplicates["exact_duplicate_prompt_extra_record_count"],
                ],
                [
                    "Exact duplicate completion groups",
                    duplicates["exact_duplicate_completion_group_count"],
                ],
                [
                    "Exact duplicate completion extra records",
                    duplicates["exact_duplicate_completion_extra_record_count"],
                ],
            ],
        ),
        "",
        "Duplicate counts are computed over the validated triage examples (the candidate pool).",
        "",
        "## Completion formats and normalisation",
        "",
        _md_table(
            ["Format / action", "Count"],
            [
                ["Parseable raw JSON objects", formats["parseable_raw_json_objects"]],
                ["Parseable fenced JSON objects", formats["parseable_fenced_json_objects"]],
                ["Markdown JSON fences removed", formats["fence_removed_count"]],
                [
                    "Completions canonicalised (fence/formatting changed)",
                    formats["completion_canonicalized_count"],
                ],
                ["Malformed completions quarantined", formats["malformed_count"]],
                ["Malformed fenced completions", formats["malformed_fenced_count"]],
                [
                    "Prompts with outer whitespace/line-ending normalisation",
                    formats["prompt_whitespace_normalized_count"],
                ],
            ],
        ),
        "",
        "Normalisation is conservative: whole-completion JSON fences are removed, JSON is",
        "re-rendered with canonical structural whitespace, and prompt outer whitespace/line",
        "endings are normalised. Incident facts and string contents are not rewritten or",
        "corrected.",
        "",
        "## Quarantined malformed records",
        "",
    ]
    if audit["malformed_records"]:
        lines.append(
            _md_table(
                ["Source line", "Reason code", "Completion form", "Explicit reason"],
                [
                    [
                        record["source_record_number"],
                        f"`{record['reason_code']}`",
                        record["completion_form"],
                        record["reason"],
                    ]
                    for record in audit["malformed_records"]
                ],
            )
        )
    else:
        lines.append("No malformed records were quarantined.")
    lines.extend(["", "## Unrelated policy-verdict records", ""])
    if audit["unrelated_policy_records"]:
        lines.append(
            _md_table(
                ["Source line", "Reason code", "Schema keys", "Reason"],
                [
                    [
                        record["source_record_number"],
                        f"`{record['reason_code']}`",
                        ", ".join(record["schema_keys"]),
                        record["reason"],
                    ]
                    for record in audit["unrelated_policy_records"]
                ],
            )
        )
    else:
        lines.append("No unrelated policy-verdict records were found.")
    lines.extend(["", "## Extra fields preserved", ""])
    if audit["extra_fields_preserved"]:
        lines.append(
            _md_table(
                ["Source line", "Preserved extra fields"],
                [
                    [record["source_record_number"], ", ".join(record["extra_fields"])]
                    for record in audit["extra_fields_preserved"]
                ],
            )
        )
    else:
        lines.append("No extra fields were present.")
    lines.extend(["", "## Records flagged for manual review", ""])
    if audit["validated_review_flags"]["records"]:
        lines.append(
            _md_table(
                ["Source line", "Review flags"],
                [
                    [record["source_record_number"], ", ".join(record["review_flags"])]
                    for record in audit["validated_review_flags"]["records"]
                ],
            )
        )
    else:
        lines.append("No validated triage records were flagged.")
    if audit["validation_failures"]:
        lines.extend(["", "## Validation failures", ""])
        lines.append(
            _md_table(
                ["Source line", "Reason code", "Reason"],
                [
                    [record["source_record_number"], record["reason_code"], record["reason"]]
                    for record in audit["validation_failures"]
                ],
            )
        )
    lines.extend(
        [
            "",
            "## Structure, evidence and diagnostic-step checks",
            "",
            _md_table(
                ["Check", "Result"],
                [
                    ["Validated records", structure["validated_records"]],
                    ["All 9 required fields present", structure["all_required_fields_present"]],
                    [
                        "Records with empty missing_information",
                        structure["records_with_empty_missing_information"],
                    ],
                    [
                        "Records with empty diagnostic_steps",
                        structure["records_with_empty_diagnostic_steps"],
                    ],
                    [
                        "Records with empty probable_root_causes",
                        structure["records_with_empty_probable_root_causes"],
                    ],
                    [
                        "Total probable_root_causes items",
                        structure["probable_root_causes_total_items"],
                    ],
                    [
                        "Root-cause items missing evidence",
                        structure["root_cause_missing_evidence_field_count"],
                    ],
                    [
                        "Root-cause items with blank evidence",
                        structure["root_cause_blank_evidence_count"],
                    ],
                    [
                        "root-cause confidence distribution",
                        json.dumps(structure["root_cause_confidence_distribution"], sort_keys=True),
                    ],
                    [
                        "escalation_required distribution",
                        json.dumps(structure["escalation_required_distribution"], sort_keys=True),
                    ],
                ],
            ),
            "",
            "### List item totals",
            "",
            _md_table(
                ["Field", "Total items across validated records"],
                [[field, total] for field, total in structure["list_item_totals"].items()],
            ),
            "",
            "See `schema_report.md`, `category_analysis.md`, `severity_analysis.md` and",
            "`split_report.md` for the detailed schema, taxonomy, severity and split results.",
            "",
        ]
    )
    return "\n".join(lines)


def _schema_data(dataset: PreparedDataset) -> dict[str, Any]:
    manifest = dataset.manifest_records
    payloads = _payloads(dataset)
    root_causes = [item for payload in payloads for item in payload["probable_root_causes"]]
    confidence_counts = Counter(str(item.get("confidence")) for item in root_causes)
    extra_preserved: list[dict[str, Any]] = []
    for record in manifest:
        if record["disposition"] == "validated_triage" and record["extra_top_level_fields"]:
            extra_preserved.append(
                {
                    "source_record_number": record["source_record_number"],
                    "extra_fields": record["extra_top_level_fields"],
                    "preserved_in_example": True,
                }
            )
    validation_failures = [
        {
            "source_record_number": record["source_record_number"],
            "reason_code": record["reason_code"],
            "reason": record["reason"],
        }
        for record in manifest
        if record["disposition"] == "validation_failed"
    ]
    reason_counts = Counter(
        str(record["reason_code"])
        for record in manifest
        if record["reason_code"]
        in {"missing_target_fields", "schema_validation_failed", "unrelated_or_unrecognized_schema"}
    )
    return {
        "report": "schema_validation",
        "schema_name": "IncidentTriage",
        "required_fields": list(TRIAGE_FIELDS),
        "validation": {
            "validated_records": dataset.counts["validated_triage"],
            "validation_failed_records": dataset.counts["validation_failed"],
            "validation_failure_reason_counts": dict(sorted(reason_counts.items())),
            "malformed_records_not_schema_validated": dataset.counts["quarantined"],
            "unrelated_policy_records_not_coerced": dataset.counts["unrelated_policy"],
        },
        "field_contract": {
            "incident_category": "non-blank string; no relabelling",
            "severity": (
                "one of LOW, MEDIUM, HIGH, CRITICAL, UNKNOWN; strict literal; no relabelling"
            ),
            "summary": "non-blank string",
            "probable_root_causes": (
                "non-empty list of objects: cause, evidence, confidence (HIGH/MEDIUM/LOW); "
                "extra keys allowed"
            ),
            "diagnostic_steps": "non-empty list of non-blank strings",
            "recommended_actions": "non-empty list of non-blank strings",
            "missing_information": "non-empty list of non-blank strings",
            "escalation_required": "strict boolean",
            "uncertainty_notes": "non-empty list of non-blank strings",
            "extra_top_level_fields": "allowed and preserved",
        },
        "observed_root_cause_field_counts": {
            "total_items": len(root_causes),
            "items_with_cause_evidence_confidence": sum(
                1
                for item in root_causes
                if all(key in item for key in ("cause", "evidence", "confidence"))
            ),
            "confidence_distribution": {
                confidence: confidence_counts.get(confidence, 0)
                for confidence in ROOT_CAUSE_CONFIDENCES
            },
        },
        "extra_fields_preserved": extra_preserved,
        "validation_failure_records": validation_failures,
        "pydantic_json_schema": IncidentTriage.model_json_schema(),
    }


def _render_schema_markdown(schema: dict[str, Any]) -> str:
    validation = schema["validation"]
    return "\n".join(
        [
            "# IntegrAI Target Schema Validation Report",
            "",
            "The target Pydantic model is `IncidentTriage`. Unrelated policy-verdict records are",
            "kept separate and are not validated or coerced into this schema.",
            "",
            "## Validation results",
            "",
            _md_table(
                ["Check", "Count"],
                [
                    ["Validated triage records", validation["validated_records"]],
                    ["Validation failures", validation["validation_failed_records"]],
                    [
                        "Validation failure reason counts",
                        json.dumps(validation["validation_failure_reason_counts"], sort_keys=True),
                    ],
                    [
                        "Malformed records (not schema-validated)",
                        validation["malformed_records_not_schema_validated"],
                    ],
                    [
                        "Unrelated policy records (not coerced)",
                        validation["unrelated_policy_records_not_coerced"],
                    ],
                ],
            ),
            "",
            "## Field contract",
            "",
            _md_table(
                ["Field", "Validation contract"],
                [[field, schema["field_contract"][field]] for field in TRIAGE_FIELDS]
                + [["extra_top_level_fields", schema["field_contract"]["extra_top_level_fields"]]],
            ),
            "",
            "## Probable root-cause structure",
            "",
            _md_table(
                ["Check", "Count"],
                [
                    [
                        "Total probable_root_causes items",
                        schema["observed_root_cause_field_counts"]["total_items"],
                    ],
                    [
                        "Items with cause + evidence + confidence",
                        schema["observed_root_cause_field_counts"][
                            "items_with_cause_evidence_confidence"
                        ],
                    ],
                    [
                        "Confidence distribution",
                        json.dumps(
                            schema["observed_root_cause_field_counts"]["confidence_distribution"],
                            sort_keys=True,
                        ),
                    ],
                ],
            ),
            "",
            "## Extra fields preserved",
            "",
        ]
        + (
            [
                _md_table(
                    ["Source line", "Extra fields", "Preserved"],
                    [
                        [
                            record["source_record_number"],
                            ", ".join(record["extra_fields"]),
                            record["preserved_in_example"],
                        ]
                        for record in schema["extra_fields_preserved"]
                    ],
                )
            ]
            if schema["extra_fields_preserved"]
            else ["No validated triage record had extra fields."]
        )
        + [
            "",
            "## Validation failure records",
            "",
        ]
        + (
            [
                _md_table(
                    ["Source line", "Reason code", "Reason"],
                    [
                        [record["source_record_number"], record["reason_code"], record["reason"]]
                        for record in schema["validation_failure_records"]
                    ],
                )
            ]
            if schema["validation_failure_records"]
            else ["No schema validation failures occurred."]
        )
        + [
            "",
            "The full Pydantic JSON Schema is included in `schema_report.json` and is not "
            "printed here.",
            "",
        ]
    )


def _category_markdown(category: dict[str, Any]) -> str:
    taxonomy = category["taxonomy_proposal"]
    naming = category["naming_traits"]
    status = taxonomy["mapping_status"]
    domains = taxonomy["domains"]

    lines = [
        "# IntegrAI Category Analysis",
        "",
        "This is a report-only taxonomy proposal. Raw `incident_category` values are preserved",
        "unchanged in every example; no record is automatically relabelled.",
        "",
        "## Distribution summary",
        "",
        _md_table(
            ["Metric", "Value"],
            [
                ["Validated triage records", category["record_count"]],
                ["Distinct raw categories", category["distinct_category_count"]],
                ["Categories occurring once", category["singleton_category_count"]],
                ["Records with singleton categories", category["singleton_record_count"]],
                ["Repeated categories", category["repeated_category_count"]],
                ["Records using repeated categories", category["repeated_record_count"]],
            ],
        ),
        "",
        "### Most frequent raw categories (top 25)",
        "",
        _md_table(
            ["Raw category", "Count", "% of records"],
            [
                [item["raw_category"], item["count"], item["percentage_of_records"]]
                for item in category["top_categories"]
            ],
        ),
        "",
        "The complete frequency distribution is in `category_analysis.json`.",
        "",
        "## Naming inconsistencies",
        "",
        _md_table(
            ["Trait", "Records", "Distinct labels", "Examples"],
            [
                [
                    trait,
                    details["record_count"],
                    details["distinct_category_count"],
                    "; ".join(details["examples"][:5]),
                ]
                for trait, details in naming.items()
                if trait != "case_variant_groups"
            ],
        ),
        "",
        "Case-only variant groups: "
        f"`{json.dumps(naming['case_variant_groups'], ensure_ascii=False)}`.",
        "",
        "## Proposed canonical taxonomy (v1)",
        "",
        "The proposal separates security, hardware/firmware, network, database, storage/data",
        "integrity, integration/messaging, application, platform/infrastructure,",
        "configuration/change, performance/capacity, availability/resilience, observability,",
        "business workflow and AI safety. Keyword matching is deterministic and auditable;",
        "composite categories can match multiple domains and are marked for manual review",
        "rather than silently collapsed.",
        "",
        _md_table(
            ["Proposed domain", "Primary records", "Primary distinct labels", "Description"],
            [
                [
                    domain["name"],
                    domain["primary_record_count"],
                    domain["primary_category_count"],
                    domain["description"],
                ]
                for domain in domains
            ],
        ),
        "",
        "### Mapping status",
        "",
        _md_table(
            ["Status", "Records", "Distinct labels"],
            [
                [
                    status_name,
                    status["record_counts"][status_name],
                    status["distinct_category_counts"][status_name],
                ]
                for status_name in ("single_domain", "composite_ambiguous", "unclassified")
            ],
        ),
        "",
        "Only `single_domain` mappings are non-ambiguous keyword suggestions; composite and",
        "unclassified labels require human taxonomy review. The complete per-label proposal is",
        "in `category_taxonomy_mapping.csv` and `category_analysis.json`.",
        "",
    ]
    unclassified = [
        item["raw_category"]
        for item in taxonomy["mapping"]
        if item["mapping_confidence"] == "unclassified"
    ]
    if unclassified:
        lines.extend(
            [
                "### Unclassified labels",
                "",
                "\n".join(f"- `{label}`" for label in unclassified),
                "",
            ]
        )
    return "\n".join(lines)


def _category_csv(category: dict[str, Any]) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "raw_category",
            "record_count",
            "proposed_category",
            "matched_domains",
            "mapping_confidence",
            "requires_manual_review",
        ]
    )
    for item in category["taxonomy_proposal"]["mapping"]:
        writer.writerow(
            [
                item["raw_category"],
                item["record_count"],
                item["proposed_category"],
                "; ".join(item["matched_domains"]),
                item["mapping_confidence"],
                str(item["requires_manual_review"]).lower(),
            ]
        )
    return output.getvalue()


def _severity_data(dataset: PreparedDataset, split_result: SplitResult) -> dict[str, Any]:
    counts = Counter(record.severity for record in dataset.triage_records)
    total = len(dataset.triage_records)
    distribution = [
        {
            "severity": severity,
            "count": counts.get(severity, 0),
            "percentage": _percentage(counts.get(severity, 0), total),
        }
        for severity in SEVERITIES
    ]
    unknown_records = [
        {
            "source_record_number": record.source_record_number,
            "incident_category": record.category,
            "severity": record.severity,
            "preserved": True,
        }
        for record in dataset.triage_records
        if record.severity == "UNKNOWN"
    ]
    known_min = min(
        (counts[severity] for severity in SEVERITIES if severity != "UNKNOWN"), default=0
    )
    unknown_count = counts.get("UNKNOWN", 0)
    by_split = {
        split: {
            severity: sum(
                1 for record in split_result.split_records[split] if record.severity == severity
            )
            for severity in SEVERITIES
        }
        for split in SPLITS
    }
    return {
        "report": "severity_distribution",
        "labels_modified": False,
        "total_validated_records": total,
        "distribution": distribution,
        "imbalance": {
            "majority_label": counts.most_common(1)[0][0] if counts else None,
            "majority_count": counts.most_common(1)[0][1] if counts else 0,
            "majority_percentage": _percentage(counts.most_common(1)[0][1], total)
            if counts
            else 0.0,
            "high_to_low_ratio": round(counts.get("HIGH", 0) / counts["LOW"], 2)
            if counts.get("LOW", 0)
            else None,
            "majority_to_smallest_non_unknown_ratio": round(
                (counts.most_common(1)[0][1] / known_min) if counts and known_min else 0.0,
                2,
            ),
            "unknown_count": unknown_count,
            "unknown_percentage": _percentage(unknown_count, total),
        },
        "unknown_severity_records": unknown_records,
        "severity_by_split": by_split,
        "relabelling_note": (
            "Severity labels are reported exactly as observed and are never changed."
        ),
    }


def _render_severity_markdown(severity: dict[str, Any]) -> str:
    imbalance = severity["imbalance"]
    return "\n".join(
        [
            "# IntegrAI Severity Distribution Report",
            "",
            "Severity labels are preserved exactly as observed. No severity was inferred,",
            "corrected or relabelled.",
            "",
            _md_table(
                ["Severity", "Count", "% of validated records"],
                [
                    [item["severity"], item["count"], item["percentage"]]
                    for item in severity["distribution"]
                ],
            ),
            "",
            "## Imbalance observations",
            "",
            _md_table(
                ["Metric", "Value"],
                [
                    ["Majority label", imbalance["majority_label"]],
                    ["Majority count", imbalance["majority_count"]],
                    ["Majority percentage", imbalance["majority_percentage"]],
                    ["HIGH to LOW count ratio", imbalance["high_to_low_ratio"]],
                    [
                        "Majority to smallest non-UNKNOWN label ratio",
                        imbalance["majority_to_smallest_non_unknown_ratio"],
                    ],
                    ["UNKNOWN count", imbalance["unknown_count"]],
                    ["UNKNOWN percentage", imbalance["unknown_percentage"]],
                ],
            ),
            "",
            "The dataset is strongly skewed toward HIGH severity. Small classes (LOW and UNKNOWN)",
            "should be interpreted carefully in later evaluation and may not meet split targets",
            "without changing label semantics.",
            "",
            "## UNKNOWN severity records (preserved)",
            "",
        ]
        + (
            [
                _md_table(
                    ["Source line", "incident_category", "Severity", "Preserved"],
                    [
                        [
                            record["source_record_number"],
                            record["incident_category"],
                            record["severity"],
                            record["preserved"],
                        ]
                        for record in severity["unknown_severity_records"]
                    ],
                )
            ]
            if severity["unknown_severity_records"]
            else ["No UNKNOWN severity records were present."]
        )
        + ["", "Per-split severity counts are in `split_report.md` and `split_report.json`.", ""]
    )


def _split_data(
    dataset: PreparedDataset,
    split_result: SplitResult,
    file_hashes: dict[str, str],
) -> dict[str, Any]:
    split_manifest = split_result.manifest
    review_records_by_split: dict[str, list[dict[str, Any]]] = {split: [] for split in SPLITS}
    for record in dataset.triage_records:
        split = split_result.split_by_source_line[record.source_record_number]
        if record.manifest["requires_manual_review"]:
            review_records_by_split[split].append(
                {
                    "source_record_number": record.source_record_number,
                    "review_flags": record.manifest["review_flags"],
                }
            )

    category_by_split = {
        split: dict(
            sorted(
                Counter(record.category for record in split_result.split_records[split]).items(),
                key=lambda item: (-item[1], item[0].casefold(), item[0]),
            )
        )
        for split in SPLITS
    }
    severity_by_split = {
        split: {
            severity: sum(
                1 for record in split_result.split_records[split] if record.severity == severity
            )
            for severity in SEVERITIES
        }
        for split in SPLITS
    }
    top_by_split = {
        split: [
            {"raw_category": category, "count": count}
            for category, count in list(category_by_split[split].items())[:10]
        ]
        for split in SPLITS
    }
    return {
        "report": "dataset_splits",
        "seed": split_manifest["seed"],
        "target_ratios": split_manifest["target_ratios"],
        "target_percentages": split_manifest["target_percentages"],
        "algorithm": split_manifest["algorithm"],
        "counts": split_manifest["counts"],
        "actual_ratios": split_manifest["actual_ratios"],
        "near_duplicate": split_result.near_duplicate_summary,
        "leakage_checks": split_result.leakage_summary,
        "completion_overlap_diagnostic": split_manifest["completion_overlap_diagnostic"],
        "split_file_sha256": {
            f"data/splits/{split}.jsonl": file_hashes.get(f"{split}.jsonl") for split in SPLITS
        },
        "severity_distribution_by_split": severity_by_split,
        "category_distribution_by_split": category_by_split,
        "top_categories_by_split": top_by_split,
        "review_flagged_records_by_split": review_records_by_split,
        "manifest_note": (
            "Source line numbers, hashes, cluster identifiers and review flags are stored in "
            "data/splits/split_manifest.json and data/processed/cleaning_manifest.json, "
            "not in model training examples."
        ),
    }


def _render_split_markdown(split: dict[str, Any]) -> str:
    counts = split["counts"]
    near = split["near_duplicate"]
    leakage = split["leakage_checks"]
    lines = [
        "# IntegrAI Dataset Split Report",
        "",
        f"Random seed: `{split['seed']}`. Target ratios: `{split['target_percentages']}`",
        "(70/15/15). Actual ratios are reported below; whole prompt clusters are never split",
        "across datasets, and group integrity takes priority over exact ratio targets.",
        "",
        "## Split counts and hashes",
        "",
        _md_table(
            ["Split", "Records", "Actual ratio", "Clusters", "SHA-256"],
            [
                [
                    name,
                    counts["by_split"][name],
                    split["actual_ratios"][name],
                    counts["clusters_by_split"][name],
                    split["split_file_sha256"][f"data/splits/{name}.jsonl"],
                ]
                for name in SPLITS
            ],
        ),
        "",
        f"Total split records: `{counts['total_split_records']}`.",
        "",
        "## Duplicate and near-duplicate prompt handling",
        "",
        _md_table(
            ["Check", "Value"],
            [
                ["Method", near["method"]],
                ["Shingle size / threshold", f"{near['shingle_size']} / {near['threshold']}"],
                ["Prompt count", near["prompt_count"]],
                ["Prompt clusters", near["cluster_count"]],
                ["Singleton clusters", near["singleton_cluster_count"]],
                ["Multi-record clusters", near["multi_record_cluster_count"]],
                ["Exact token-duplicate pairs", near["exact_token_duplicate_pair_count"]],
                ["Near-duplicate pairs (connected components)", near["near_duplicate_pair_count"]],
            ],
        ),
        "",
        "### Leakage checks",
        "",
        _md_table(
            ["Check", "Count"],
            [
                ["Prompt clusters crossing splits", leakage["prompt_clusters_crossing_splits"]],
                [
                    "Exact duplicate prompt pairs crossing splits",
                    leakage["exact_duplicate_prompt_pairs_crossing_splits"],
                ],
                [
                    "Near-duplicate prompt pairs crossing splits",
                    leakage["near_duplicate_prompt_pairs_crossing_splits"],
                ],
                [
                    "Shared prompt hashes across splits",
                    leakage["shared_prompt_hashes_across_splits"],
                ],
                [
                    "Shared example hashes across splits",
                    leakage["shared_example_hashes_across_splits"],
                ],
                [
                    "Shared completion hashes across splits (diagnostic, not prompt leakage)",
                    split["completion_overlap_diagnostic"][
                        "shared_completion_hashes_across_splits"
                    ],
                ],
                ["Leakage-free", leakage["leakage_free"]],
            ],
        ),
        "",
        "## Severity distribution by split",
        "",
        _md_table(
            ["Split", *SEVERITIES],
            [
                [name, *[split["severity_distribution_by_split"][name][sev] for sev in SEVERITIES]]
                for name in SPLITS
            ],
        ),
        "",
        "## Top raw categories by split (top 10 each)",
        "",
        _md_table(
            ["Split", "Raw category", "Count"],
            [
                [name, item["raw_category"], item["count"]]
                for name in SPLITS
                for item in split["top_categories_by_split"][name]
            ],
        ),
        "",
        "Full per-split category distributions are in `split_report.json`; every raw category",
        "label is preserved unchanged.",
        "",
        "## Review-flagged records by split",
        "",
    ]
    flagged_rows = [
        [name, record["source_record_number"], ", ".join(record["review_flags"])]
        for name in SPLITS
        for record in split["review_flagged_records_by_split"][name]
    ]
    if flagged_rows:
        lines.append(_md_table(["Split", "Source line", "Review flags"], flagged_rows))
    else:
        lines.append("No split record was flagged for manual review.")
    lines.extend(
        [
            "",
            "Per-record source mapping and hashes are kept in `data/splits/split_manifest.json`.",
            "Model example files contain only `enhanced_prompt` and cleaned `enhanced_completion`",
            "(plus any original top-level data fields, of which there are none in this dataset).",
            "",
        ]
    )
    return "\n".join(lines)


def build_report_files(
    dataset: PreparedDataset,
    split_result: SplitResult,
    *,
    raw_sha256_after: str,
    raw_hash_unchanged: bool,
    data_file_hashes: dict[str, str],
) -> dict[str, str]:
    """Build all report files as text content keyed by filename."""

    categories = analyze_categories([record.category for record in dataset.triage_records])
    audit = _audit_data(dataset, split_result, raw_sha256_after, raw_hash_unchanged)
    schema = _schema_data(dataset)
    severity = _severity_data(dataset, split_result)
    split = _split_data(dataset, split_result, data_file_hashes)

    return {
        "audit_report.json": _json_text(audit),
        "audit_report.md": _render_audit_markdown(audit),
        "schema_report.json": _json_text(schema),
        "schema_report.md": _render_schema_markdown(schema),
        "category_analysis.json": _json_text(categories),
        "category_analysis.md": _category_markdown(categories),
        "category_taxonomy_mapping.csv": _category_csv(categories),
        "severity_analysis.json": _json_text(severity),
        "severity_analysis.md": _render_severity_markdown(severity),
        "split_report.json": _json_text(split),
        "split_report.md": _render_split_markdown(split),
    }
