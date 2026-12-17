"""Target incident-triage schema and related constants."""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool

TRIAGE_FIELDS: tuple[str, ...] = (
    "incident_category",
    "severity",
    "summary",
    "probable_root_causes",
    "diagnostic_steps",
    "recommended_actions",
    "missing_information",
    "escalation_required",
    "uncertainty_notes",
)

TRIAGE_FIELD_SET = frozenset(TRIAGE_FIELDS)
SEVERITIES: tuple[str, ...] = ("LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN")
SEVERITY_SET = frozenset(SEVERITIES)
ROOT_CAUSE_CONFIDENCES: tuple[str, ...] = ("HIGH", "MEDIUM", "LOW")

POLICY_MARKER_FIELDS = frozenset({"verdict", "policy_reference", "rationale"})


def _require_non_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


NonBlankStr = Annotated[str, AfterValidator(_require_non_blank)]


class ProbableRootCause(BaseModel):
    """A probable cause with its supporting evidence and stated confidence.

    Unknown extra keys are preserved rather than rejected or discarded.
    """

    model_config = ConfigDict(extra="allow")

    cause: NonBlankStr
    evidence: NonBlankStr
    confidence: Literal["HIGH", "MEDIUM", "LOW"]


class IncidentTriage(BaseModel):
    """Target output schema for incident-triage records.

    Validation is intentionally strict about types while preserving any extra
    fields supplied by the source data (for example `packet_capture_filters`).
    Severity values are never rewritten; observed `UNKNOWN` values are valid.
    """

    model_config = ConfigDict(extra="allow")

    incident_category: NonBlankStr
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN"]
    summary: NonBlankStr
    probable_root_causes: list[ProbableRootCause] = Field(min_length=1)
    diagnostic_steps: list[NonBlankStr] = Field(min_length=1)
    recommended_actions: list[NonBlankStr] = Field(min_length=1)
    missing_information: list[NonBlankStr] = Field(min_length=1)
    escalation_required: StrictBool
    uncertainty_notes: list[NonBlankStr] = Field(min_length=1)


def is_policy_verdict_record(record: dict[str, Any]) -> bool:
    """Return whether a parsed object looks like an unrelated policy-verdict record."""

    keys = set(record)
    if keys & TRIAGE_FIELD_SET:
        return False
    return "verdict" in keys and bool(keys & {"policy_reference", "rationale"})
