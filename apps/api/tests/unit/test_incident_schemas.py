from typing import Any

import pytest
from pydantic import ValidationError

from integrai_api.schemas.incident import (
    Confidence,
    IncidentCreate,
    IncidentStatus,
    ProbableRootCause,
    Severity,
    TriageResult,
    TriageState,
    TriageStatus,
)


def _valid_payload() -> dict[str, Any]:
    return {
        "title": "Checkout API latency spike",
        "description": "p99 latency rose after the latest deployment and requests are timing out.",
        "category": "Performance / Latency",
        "severity": "HIGH",
        "service": "checkout-api",
        "environment": "production",
    }


def test_incident_create_trims_text_and_normalises_severity() -> None:
    payload = _valid_payload()
    payload["title"] = "  Checkout API latency spike  "
    payload["severity"] = "critical"
    payload["service"] = "  checkout-api  "

    incident = IncidentCreate.model_validate(payload)

    assert incident.title == "Checkout API latency spike"
    assert incident.category == "Performance / Latency"
    assert incident.severity is Severity.CRITICAL
    assert incident.service == "checkout-api"


def test_blank_optional_fields_become_none() -> None:
    payload = _valid_payload()
    payload["service"] = "   "
    payload["environment"] = ""

    incident = IncidentCreate.model_validate(payload)

    assert incident.service is None
    assert incident.environment is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "  ab  "),
        ("title", "x" * 161),
        ("description", "  too short  "),
        ("description", "x" * 10001),
        ("category", "x"),
        ("severity", "SEVERE"),
        ("service", "x" * 121),
        ("environment", "x" * 121),
    ],
)
def test_incident_create_rejects_invalid_field_values(field: str, value: str) -> None:
    payload = _valid_payload()
    payload[field] = value

    with pytest.raises(ValidationError):
        IncidentCreate.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_id", "attacker-tenant"),
        ("status", "open"),
        ("triage", {"status": "completed"}),
        ("created_at", "2026-12-17T00:00:00Z"),
    ],
)
def test_incident_create_forbids_client_owned_fields(field: str, value: object) -> None:
    payload = _valid_payload()
    payload[field] = value

    with pytest.raises(ValidationError):
        IncidentCreate.model_validate(payload)


def _triage_result() -> TriageResult:
    return TriageResult(
        probable_root_causes=[
            ProbableRootCause(
                cause="Connection pool exhaustion",
                evidence="Logs show pool acquisition timeouts before the latency spike.",
                confidence=Confidence.HIGH,
            )
        ],
        diagnostic_steps=["Inspect pool saturation metrics"],
        recommended_actions=["Verify pool limits before changing configuration"],
        missing_information=["Connection pool configuration"],
        uncertainty_notes=["The exact deployment change was not supplied"],
    )


def test_completed_triage_requires_result_and_model() -> None:
    valid = TriageState(
        status=TriageStatus.COMPLETED,
        provider="test-provider",
        model="test-model",
        result=_triage_result(),
    )
    assert valid.result is not None
    assert valid.result.probable_root_causes[0].confidence is Confidence.HIGH

    with pytest.raises(ValidationError):
        TriageState(status=TriageStatus.COMPLETED, provider="test-provider", model="test-model")

    with pytest.raises(ValidationError):
        TriageState(
            status=TriageStatus.COMPLETED,
            provider="test-provider",
            model=None,
            result=_triage_result(),
        )


@pytest.mark.parametrize("status", [TriageStatus.UNAVAILABLE, TriageStatus.FAILED])
def test_unavailable_or_failed_triage_cannot_include_result(status: TriageStatus) -> None:
    with pytest.raises(ValidationError):
        TriageState(
            status=status,
            provider="test-provider",
            reason="No provider is available.",
            result=_triage_result(),
        )


def test_incident_status_defaults_to_open() -> None:
    assert IncidentStatus.OPEN.value == "open"
