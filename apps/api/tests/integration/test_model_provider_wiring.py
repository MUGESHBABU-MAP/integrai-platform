from typing import Literal

from fastapi.testclient import TestClient
from pydantic import SecretStr
from tests.fakes import InMemoryIncidentRepository

from integrai_api.api.dependencies import get_incident_repository, get_model_provider
from integrai_api.app import create_app
from integrai_api.core.config import Settings
from integrai_api.providers.model import ModelProviderInfo, TriageRequest
from integrai_api.schemas.incident import TriageResult

_EXPECTED_RESULT_FIELDS = {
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


def _payload() -> dict[str, object]:
    return {
        "title": "Checkout API latency spike",
        "description": "p99 latency rose after the latest deployment and requests are timing out.",
        "category": "Performance / Latency",
        "severity": "HIGH",
        "service": "checkout-api",
        "environment": "production",
        "raw_logs": "2026-12-17T09:00:00Z ERROR message processing failed",
    }


def _settings(*, model_provider: Literal["unavailable", "mock"] = "unavailable") -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        model_provider=model_provider,
        log_level="INFO",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai_test"),
        mongodb_database="integrai_test",
        cors_origins=["http://testserver"],
    )


def test_app_factory_wires_explicit_mock_provider_with_synthetic_metadata() -> None:
    settings = _settings(model_provider="mock")
    repository = InMemoryIncidentRepository()
    application = create_app(settings)
    application.dependency_overrides[get_incident_repository] = lambda: repository

    with TestClient(application, raise_server_exceptions=False) as client:
        status_response = client.get("/api/v1/model/status")
        incident_response = client.post("/api/v1/incidents", json=_payload())

    assert status_response.status_code == 200
    status = status_response.json()
    assert status["available"] is True
    assert status["provider"] == "mock"
    assert status["model"] == "mock-incident-triage-v1"
    assert status["synthetic"] is True
    assert "not real ai inference" in status["reason"].lower()

    assert incident_response.status_code == 201
    triage = incident_response.json()["triage"]
    assert triage["status"] == "completed"
    assert triage["provider"] == "mock"
    assert triage["model"] == "mock-incident-triage-v1"
    assert triage["synthetic"] is True
    result = triage["result"]
    assert set(result) == _EXPECTED_RESULT_FIELDS
    assert result["probable_root_causes"]
    assert result["diagnostic_steps"]
    assert result["recommended_actions"]
    assert result["missing_information"]
    assert result["uncertainty_notes"]
    assert "illustrative synthetic output" in result["probable_root_causes"][0]["evidence"].lower()
    assert repository.stored_records()[0].triage.synthetic is True


def test_mock_provider_is_not_a_fallback_when_configured_provider_fails() -> None:
    class _StubFailingProvider:
        def __init__(self) -> None:
            self.info = ModelProviderInfo(
                provider="stub-real",
                model="real-model-test",
                available=True,
                reason=None,
                synthetic=False,
            )

        async def status(self) -> ModelProviderInfo:
            return self.info

        async def triage(self, request: TriageRequest) -> TriageResult:
            del request
            raise RuntimeError("simulated real provider failure")

        async def aclose(self) -> None:
            return None

    settings = _settings()
    repository = InMemoryIncidentRepository()
    application = create_app(settings)
    application.dependency_overrides[get_incident_repository] = lambda: repository
    application.dependency_overrides[get_model_provider] = lambda: _StubFailingProvider()

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.post("/api/v1/incidents", json=_payload())

    assert response.status_code == 201
    triage = response.json()["triage"]
    assert triage["status"] == "failed"
    assert triage["provider"] == "stub-real"
    assert triage["synthetic"] is False
    assert triage["result"] is None
    assert repository.stored_records()[0].triage.result is None
