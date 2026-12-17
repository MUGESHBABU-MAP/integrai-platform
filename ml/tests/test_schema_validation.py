"""Tests for the Pydantic incident-triage target schema."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from integrai_ml.schema import IncidentTriage, is_policy_verdict_record
from tests.helpers import make_policy_payload, make_triage_payload


def test_valid_payload_passes_and_preserves_extra_fields() -> None:
    payload = make_triage_payload(
        packet_capture_filters=["eapol", "wlan.addr == <DEVICE_MAC> && eapol"]
    )

    model = IncidentTriage.model_validate(payload)
    dumped = model.model_dump(mode="python")

    assert dumped["severity"] == "HIGH"
    assert dumped["packet_capture_filters"] == payload["packet_capture_filters"]
    assert model.model_extra == {"packet_capture_filters": payload["packet_capture_filters"]}


def test_unknown_severity_is_valid_and_not_relabelled() -> None:
    payload = make_triage_payload(severity="UNKNOWN")
    model = IncidentTriage.model_validate(payload)

    assert model.severity == "UNKNOWN"
    assert model.model_dump(mode="python")["severity"] == "UNKNOWN"


@pytest.mark.parametrize(
    "overrides",
    [
        {"severity": "SEVERE"},
        {"severity": "high"},
        {"escalation_required": "true"},
        {"summary": "   "},
        {"probable_root_causes": []},
        {"diagnostic_steps": []},
        {"missing_information": []},
        {"uncertainty_notes": [""]},
        {"diagnostic_steps": ["   "]},
        {"probable_root_causes": [{"cause": "c", "evidence": "e", "confidence": "VERY_HIGH"}]},
        {"probable_root_causes": [{"cause": "c", "confidence": "HIGH"}]},
        {"probable_root_causes": [{"cause": " ", "evidence": "e", "confidence": "HIGH"}]},
    ],
)
def test_invalid_triage_payloads_fail_validation(overrides: dict[str, Any]) -> None:
    payload = make_triage_payload(**overrides)

    with pytest.raises(ValidationError):
        IncidentTriage.model_validate(payload)


def test_missing_required_triage_field_fails_validation() -> None:
    payload = make_triage_payload()
    del payload["uncertainty_notes"]

    with pytest.raises(ValidationError):
        IncidentTriage.model_validate(payload)


def test_policy_verdict_record_is_recognised_as_unrelated() -> None:
    policy = make_policy_payload()

    assert is_policy_verdict_record(policy) is True
    assert is_policy_verdict_record(make_triage_payload()) is False
    assert is_policy_verdict_record({"foo": "bar"}) is False
