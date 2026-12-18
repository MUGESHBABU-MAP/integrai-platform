import asyncio
from dataclasses import replace
from typing import Any

from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import TriageRequest
from integrai_api.schemas.incident import Confidence, Severity, TriageResult

_EXPECTED_FIELDS = {
    "incident_category",
    "severity",
    "summary",
    "probable_root_causes",
    "diagnostic_steps",
    "recommended_actions",
    "missing_information",
    "escalation_required",
    "uncertainty_notes",
}


def _request() -> TriageRequest:
    return TriageRequest(
        title="Checkout API latency spike",
        description="p99 latency rose after the latest deployment and requests are timing out.",
        category="Performance / Latency",
        severity="HIGH",
        service="checkout-api",
        environment="production",
        raw_logs="2026-12-17T09:00:00Z ERROR message processing failed",
    )


def _with(**changes: Any) -> TriageRequest:
    return replace(_request(), **changes)


def test_mock_provider_reports_explicit_synthetic_metadata() -> None:
    info = MockModelProvider().info

    assert info.provider == "mock"
    assert info.model == "mock-incident-triage-v1"
    assert info.available is True
    assert info.synthetic is True
    assert info.reason is not None
    assert "synthetic" in info.reason.lower()
    assert "not real ai inference" in info.reason.lower()


def test_mock_provider_is_deterministic_for_identical_requests() -> None:
    provider = MockModelProvider()
    request = _request()

    first = asyncio.run(provider.triage(request))
    second = asyncio.run(provider.triage(request))

    assert first == second
    assert first.model_dump() == second.model_dump()


def test_mock_provider_returns_complete_nine_field_result() -> None:
    result = asyncio.run(MockModelProvider().triage(_request()))

    assert isinstance(result, TriageResult)
    assert set(result.model_dump()) == _EXPECTED_FIELDS
    assert result.incident_category == "Performance / Latency"
    assert result.severity is Severity.HIGH
    assert "Checkout API latency spike" in result.summary
    assert "synthetic" in result.summary.lower()
    assert result.probable_root_causes
    assert result.diagnostic_steps
    assert result.recommended_actions
    assert result.missing_information
    assert result.uncertainty_notes
    assert result.probable_root_causes[0].confidence is Confidence.LOW
    assert result.escalation_required is True


def test_mock_provider_labels_evidence_and_recommendations_as_illustrative_synthetic() -> None:
    result = asyncio.run(MockModelProvider().triage(_request()))

    evidence = result.probable_root_causes[0].evidence.lower()
    assert "illustrative synthetic output" in evidence
    assert "not derived from or verified" in evidence
    for action in result.recommended_actions:
        assert "illustrative synthetic output" in action.lower()
    for step in result.diagnostic_steps:
        assert "illustrative synthetic output" in step.lower()
    assert any("deliberately ignored" in note.lower() for note in result.uncertainty_notes)


def test_mock_provider_handles_incomplete_input_honestly() -> None:
    request = _with(service=None, environment=None, raw_logs=None)

    result = asyncio.run(MockModelProvider().triage(request))

    missing = " ".join(result.missing_information).lower()
    assert "service" in missing
    assert "environment" in missing
    assert "raw logs" in missing
    uncertainty = " ".join(result.uncertainty_notes).lower()
    assert "no raw logs were supplied" in uncertainty
    assert "context fields were missing" in uncertainty
    assert "no raw logs were supplied" in result.probable_root_causes[0].evidence.lower()


def test_mock_provider_derives_severity_and_escalation_from_request() -> None:
    provider = MockModelProvider()

    critical = asyncio.run(provider.triage(_with(severity="critical")))
    low = asyncio.run(provider.triage(_with(severity="LOW", raw_logs=None)))
    unknown = asyncio.run(provider.triage(_with(severity="NOT-A-SEVERITY")))

    assert critical.severity is Severity.CRITICAL
    assert critical.escalation_required is True
    assert low.severity is Severity.LOW
    assert low.escalation_required is False
    assert unknown.severity is Severity.UNKNOWN
    assert unknown.escalation_required is True
