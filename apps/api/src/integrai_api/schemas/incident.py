"""Request, response and storage contracts for technical incidents and triage."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class Severity(StrEnum):
    """Supported incident severity levels."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class IncidentStatus(StrEnum):
    """Lifecycle status of an incident."""

    OPEN = "open"


class TriageStatus(StrEnum):
    """Outcome of attempting model-backed triage for an incident."""

    COMPLETED = "completed"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class Confidence(StrEnum):
    """Confidence attached to a probable root cause."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ProbableRootCause(BaseModel):
    """One probable cause with the evidence that supports it."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cause: ShortText
    evidence: ShortText
    confidence: Confidence


class TriageResult(BaseModel):
    """Structured triage output aligned with the trained ``IncidentTriage`` schema."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    incident_category: ShortText
    severity: Severity
    summary: ShortText
    probable_root_causes: list[ProbableRootCause] = Field(min_length=1, max_length=20)
    diagnostic_steps: list[ShortText] = Field(min_length=1, max_length=50)
    recommended_actions: list[ShortText] = Field(min_length=1, max_length=50)
    missing_information: list[ShortText] = Field(min_length=1, max_length=50)
    escalation_required: StrictBool
    uncertainty_notes: list[ShortText] = Field(min_length=1, max_length=50)


class TriageState(BaseModel):
    """Triage outcome persisted alongside an incident."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: TriageStatus
    provider: ShortText
    model: str | None = Field(default=None, max_length=200)
    synthetic: bool = False
    reason: str | None = Field(default=None, max_length=500)
    result: TriageResult | None = None

    @model_validator(mode="after")
    def validate_result_consistency(self) -> Self:
        if self.status is TriageStatus.COMPLETED:
            if self.result is None:
                raise ValueError("completed triage requires a structured result")
            if self.model is None:
                raise ValueError("completed triage requires a model identifier")
        elif self.result is not None:
            raise ValueError("only completed triage may include a structured result")
        return self


class IncidentCreate(BaseModel):
    """Payload accepted when submitting a technical incident."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=10, max_length=10000)
    category: str = Field(min_length=2, max_length=100)
    severity: Severity
    service: str | None = Field(default=None, max_length=120)
    environment: str | None = Field(default=None, max_length=120)
    raw_logs: str | None = Field(default=None, max_length=20000)

    @field_validator("severity", mode="before")
    @classmethod
    def normalise_severity(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("service", "environment", "raw_logs")
    @classmethod
    def empty_optional_text_is_none(cls, value: str | None) -> str | None:
        return value or None


class StoredIncident(BaseModel):
    """Tenant-owned incident record as persisted in MongoDB."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    tenant_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=10000)
    category: str = Field(min_length=1, max_length=100)
    severity: Severity
    service: str | None = Field(default=None, max_length=120)
    environment: str | None = Field(default=None, max_length=120)
    raw_logs: str | None = Field(default=None, max_length=20000)
    status: IncidentStatus = IncidentStatus.OPEN
    created_at: AwareDatetime
    updated_at: AwareDatetime
    triage: TriageState


class IncidentResponse(BaseModel):
    """Public incident representation returned by the API."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str
    title: str
    description: str
    category: str
    severity: Severity
    service: str | None
    environment: str | None
    raw_logs: str | None
    status: IncidentStatus
    created_at: datetime
    updated_at: datetime
    triage: TriageState

    @classmethod
    def from_stored(cls, incident: StoredIncident) -> "IncidentResponse":
        """Map a persisted tenant-owned record to its public representation."""

        return cls.model_validate(incident.model_dump(exclude={"tenant_id"}))


class IncidentListResponse(BaseModel):
    """List of incidents for the current server-resolved tenant."""

    model_config = ConfigDict(extra="forbid")

    items: list[IncidentResponse]
    total: int = Field(ge=0)
