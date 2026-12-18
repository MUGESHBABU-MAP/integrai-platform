from typing import Any

import pytest
from pydantic import ValidationError

from integrai_api.schemas.incident import (
    Confidence,
    IncidentCreate,
    IncidentStatus,
    ProbableRootCause,
    Severity,
    StoredIncident,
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
    payload["raw_logs"] = "  ERROR message processing failed\n  retry scheduled  "

    incident = IncidentCreate.model_validate(payload)

    assert incident.title == "Checkout API latency spike"
    assert incident.category == "Performance / Latency"
    assert incident.severity is Severity.CRITICAL
    assert incident.service == "checkout-api"
    assert incident.raw_logs == "ERROR message processing failed\n  retry scheduled"


def test_blank_optional_fields_become_none() -> None:
    payload = _valid_payload()
    payload["service"] = "   "
    payload["environment"] = ""
    payload["raw_logs"] = "  \n  "

    incident = IncidentCreate.model_validate(payload)

    assert incident.service is None
    assert incident.environment is None
    assert incident.raw_logs is None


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
        ("raw_logs", "x" * 20001),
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
        incident_category="Performance / Latency",
        severity=Severity.HIGH,
        summary="Checkout API latency rose after deployment due to connection pool exhaustion.",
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
        escalation_required=True,
        uncertainty_notes=["The exact deployment change was not supplied"],
    )


def test_completed_triage_requires_result_and_model() -> None:
    valid = TriageState(
        status=TriageStatus.COMPLETED,
        provider="test-provider",
        model="test-model",
        result=_triage_result(),
    )
    assert valid.synthetic is False
    assert valid.result is not None
    assert valid.result.probable_root_causes[0].confidence is Confidence.HIGH
    assert valid.result.escalation_required is True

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


@pytest.mark.parametrize(
    "field",
    [
        "incident_category",
        "severity",
        "summary",
        "probable_root_causes",
        "diagnostic_steps",
        "recommended_actions",
        "missing_information",
        "escalation_required",
        "uncertainty_notes",
    ],
)
def test_triage_result_requires_all_trained_schema_fields(field: str) -> None:
    payload = _triage_result().model_dump()
    payload.pop(field)

    with pytest.raises(ValidationError):
        TriageResult.model_validate(payload)


@pytest.mark.parametrize(
    "field",
    [
        "probable_root_causes",
        "diagnostic_steps",
        "recommended_actions",
        "missing_information",
        "uncertainty_notes",
    ],
)
def test_triage_result_requires_non_empty_lists(field: str) -> None:
    payload = _triage_result().model_dump()
    payload[field] = []

    with pytest.raises(ValidationError):
        TriageResult.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("incident_category", "   "),
        ("severity", "SEVERE"),
        ("summary", ""),
        ("escalation_required", "true"),
        ("diagnostic_steps", ["   "]),
    ],
)
def test_triage_result_rejects_invalid_values(field: str, value: object) -> None:
    payload = _triage_result().model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        TriageResult.model_validate(payload)


def test_triage_state_defaults_synthetic_to_false() -> None:
    state = TriageState(
        status=TriageStatus.UNAVAILABLE,
        provider="unavailable",
        model=None,
        reason="No trained model or verified inference endpoint is configured.",
    )

    assert state.synthetic is False
    assert state.result is None


def test_legacy_stored_incident_with_null_triage_result_still_validates() -> None:
    stored = StoredIncident.model_validate(
        {
            "id": "legacy-incident",
            "tenant_id": "local-dev",
            "title": "Legacy incident",
            "description": "Stored before triage result fields were introduced.",
            "category": "Performance / Latency",
            "severity": "HIGH",
            "status": "open",
            "created_at": "2026-12-17T00:00:00Z",
            "updated_at": "2026-12-17T00:00:00Z",
            "triage": {
                "status": "unavailable",
                "provider": "unavailable",
                "model": None,
                "reason": "No trained model or verified inference endpoint is configured.",
                "result": None,
            },
        }
    )

    assert stored.triage.result is None
    assert stored.triage.synthetic is False


def test_incident_status_defaults_to_open() -> None:
    assert IncidentStatus.OPEN.value == "open"
