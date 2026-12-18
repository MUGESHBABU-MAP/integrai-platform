from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from tests.fakes import (
    FailingIncidentRepository,
    FailingUpdateIncidentRepository,
    InMemoryIncidentRepository,
)

from integrai_api.api.dependencies import (
    get_app_settings,
    get_incident_repository,
    get_model_provider,
)
from integrai_api.core.config import Settings
from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import (
    ModelProviderInfo,
    TriageRequest,
    UnavailableModelProvider,
)
from integrai_api.schemas.incident import (
    Confidence,
    ProbableRootCause,
    TriageResult,
    TriageStatus,
)

_RESULT_FIELDS = {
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


def _payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "title": "Checkout API latency spike",
        "description": "p99 latency rose after the latest deployment and requests are timing out.",
        "category": "Performance / Latency",
        "severity": "HIGH",
        "service": "checkout-api",
        "environment": "production",
        "raw_logs": "2026-12-17T09:00:00Z ERROR message processing failed\nretry scheduled",
    }
    payload.update(overrides)
    return payload


def _triage_result() -> TriageResult:
    return TriageResult(
        incident_category="Performance / Latency",
        severity="HIGH",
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


class _StubModelProvider:
    def __init__(self, *, available: bool, fail: bool = False, synthetic: bool = False) -> None:
        self._available = available
        self._fail = fail
        self._info = ModelProviderInfo(
            provider="stub-qwen",
            model="qwen-triage-test" if available else None,
            available=available,
            reason=None if available else "No verified endpoint is configured.",
            synthetic=synthetic,
        )

    @property
    def info(self) -> ModelProviderInfo:
        return self._info

    async def status(self) -> ModelProviderInfo:
        return self._info

    async def triage(self, request: TriageRequest) -> TriageResult:
        del request
        if self._fail:
            raise RuntimeError("simulated provider failure")
        return _triage_result()

    async def aclose(self) -> None:
        return None


def test_create_incident_stores_honest_unavailable_triage_state(
    client: TestClient, fake_incident_repository: InMemoryIncidentRepository
) -> None:
    response = client.post("/api/v1/incidents", json=_payload())

    assert response.status_code == 201
    assert response.headers["X-Request-ID"]
    body = response.json()
    assert body["status"] == "open"
    assert body["severity"] == "HIGH"
    assert body["category"] == "Performance / Latency"
    assert body["service"] == "checkout-api"
    assert body["environment"] == "production"
    assert body["raw_logs"] == (
        "2026-12-17T09:00:00Z ERROR message processing failed\nretry scheduled"
    )
    assert "tenant_id" not in body
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")
    assert body["triage"] == {
        "status": "unavailable",
        "provider": "unavailable",
        "model": None,
        "synthetic": False,
        "reason": "No trained model or verified inference endpoint is configured.",
        "result": None,
    }
    stored = fake_incident_repository.stored_records()
    assert len(stored) == 1
    assert stored[0].tenant_id == "local-dev"
    assert stored[0].id == body["id"]
    assert stored[0].raw_logs == body["raw_logs"]


def test_create_incident_forbids_client_supplied_tenant_or_status(client: TestClient) -> None:
    response = client.post(
        "/api/v1/incidents",
        json=_payload(tenant_id="other-tenant", status="resolved"),
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Request validation failed."
    assert {detail["location"][-1] for detail in error["details"]} == {"tenant_id", "status"}
    assert "other-tenant" not in response.text


def test_create_incident_validation_errors_do_not_echo_raw_input(client: TestClient) -> None:
    response = client.post(
        "/api/v1/incidents",
        json=_payload(
            title="  x  ",
            description="short",
            category="",
            severity="SEVERE",
            raw_logs="x" * 20001,
        ),
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert all("input" not in detail for detail in error["details"])
    assert {detail["location"][-1] for detail in error["details"]} >= {
        "title",
        "description",
        "category",
        "severity",
        "raw_logs",
    }
    assert "SEVERE" not in response.text


def test_list_incidents_returns_newest_first_and_omits_other_tenants(
    app: FastAPI,
    client: TestClient,
    fake_incident_repository: InMemoryIncidentRepository,
) -> None:
    first = client.post("/api/v1/incidents", json=_payload(title="First incident record"))
    second = client.post("/api/v1/incidents", json=_payload(title="Second incident record"))
    assert first.status_code == second.status_code == 201

    response = client.get("/api/v1/incidents")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["id"] for item in body["items"]] == [
        second.json()["id"],
        first.json()["id"],
    ]
    assert body["items"][0]["title"] == "Second incident record"
    assert "tenant_id" not in body["items"][0]

    other_settings = Settings(
        _env_file=None,
        environment="test",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai_test"),
        cors_origins=["http://testserver"],
        local_tenant_id="tenant-b",
    )
    app.dependency_overrides[get_app_settings] = lambda: other_settings

    other_list = client.get("/api/v1/incidents")
    assert other_list.status_code == 200
    assert other_list.json() == {"items": [], "total": 0}

    other_detail = client.get(f"/api/v1/incidents/{first.json()['id']}")
    assert other_detail.status_code == 404
    assert other_detail.json()["error"]["code"] == "not_found"
    assert other_detail.json()["error"]["message"] == "Incident not found."

    # The fixture repository still proves both records are tenant-owned.
    assert {record.tenant_id for record in fake_incident_repository.stored_records()} == {
        "local-dev"
    }


def test_get_incident_returns_full_detail_and_unknown_id_returns_404(client: TestClient) -> None:
    created = client.post("/api/v1/incidents", json=_payload())
    assert created.status_code == 201
    incident_id = created.json()["id"]

    response = client.get(f"/api/v1/incidents/{incident_id}")

    assert response.status_code == 200
    assert response.json() == created.json()

    missing = client.get("/api/v1/incidents/not-a-real-incident")
    assert missing.status_code == 404
    error = missing.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Incident not found."
    assert missing.headers["X-Request-ID"] == error["request_id"]


def test_retriage_unavailable_incident_with_mock_provider_returns_completed_synthetic(
    app: FastAPI,
    client: TestClient,
    fake_incident_repository: InMemoryIncidentRepository,
) -> None:
    created = client.post("/api/v1/incidents", json=_payload())
    assert created.status_code == 201
    original = created.json()
    assert original["triage"]["status"] == "unavailable"
    app.dependency_overrides[get_model_provider] = lambda: MockModelProvider()

    response = client.post(f"/api/v1/incidents/{original['id']}/triage")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
    body = response.json()
    assert body["id"] == original["id"]
    assert body["title"] == original["title"]
    assert body["description"] == original["description"]
    assert body["raw_logs"] == original["raw_logs"]
    assert body["created_at"] == original["created_at"]
    assert body["updated_at"] != original["updated_at"]
    triage = body["triage"]
    assert triage["status"] == "completed"
    assert triage["provider"] == "mock"
    assert triage["model"] == "mock-incident-triage-v1"
    assert triage["synthetic"] is True
    assert triage["reason"] is None
    result = triage["result"]
    assert set(result) == _RESULT_FIELDS
    assert result["probable_root_causes"]
    assert result["diagnostic_steps"]
    assert result["recommended_actions"]
    assert result["missing_information"]
    assert result["uncertainty_notes"]
    assert "illustrative synthetic output" in result["probable_root_causes"][0]["evidence"].lower()
    stored = fake_incident_repository.stored_records()
    assert len(stored) == 1
    assert stored[0].id == original["id"]
    assert stored[0].triage.synthetic is True
    listed = client.get("/api/v1/incidents")
    assert listed.json()["total"] == 1


def test_retriage_with_unavailable_provider_records_unavailable_state(
    app: FastAPI,
    client: TestClient,
    fake_incident_repository: InMemoryIncidentRepository,
) -> None:
    app.dependency_overrides[get_model_provider] = lambda: _StubModelProvider(available=True)
    created = client.post("/api/v1/incidents", json=_payload())
    assert created.json()["triage"]["status"] == "completed"
    incident_id = created.json()["id"]
    app.dependency_overrides[get_model_provider] = lambda: UnavailableModelProvider()

    response = client.post(f"/api/v1/incidents/{incident_id}/triage")

    assert response.status_code == 200
    assert response.json()["triage"] == {
        "status": "unavailable",
        "provider": "unavailable",
        "model": None,
        "synthetic": False,
        "reason": "No trained model or verified inference endpoint is configured.",
        "result": None,
    }
    assert len(fake_incident_repository.stored_records()) == 1


def test_retriage_provider_failure_records_failed_without_mock_fallback(
    app: FastAPI,
    client: TestClient,
    fake_incident_repository: InMemoryIncidentRepository,
) -> None:
    created = client.post("/api/v1/incidents", json=_payload())
    incident_id = created.json()["id"]
    app.dependency_overrides[get_model_provider] = lambda: _StubModelProvider(
        available=True, fail=True
    )

    response = client.post(f"/api/v1/incidents/{incident_id}/triage")

    assert response.status_code == 200
    triage = response.json()["triage"]
    assert triage["status"] == "failed"
    assert triage["provider"] == "stub-qwen"
    assert triage["synthetic"] is False
    assert triage["result"] is None
    assert triage["reason"] == "The model provider could not complete triage for this incident."
    stored = fake_incident_repository.stored_records()
    assert len(stored) == 1
    assert stored[0].id == incident_id


def test_retriage_missing_incident_returns_safe_404_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/incidents/not-a-real-incident/triage")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Incident not found."
    assert response.headers["X-Request-ID"] == error["request_id"]


def test_retriage_storage_failure_returns_safe_503_and_keeps_incident(
    app: FastAPI, client: TestClient
) -> None:
    repository = FailingUpdateIncidentRepository()
    app.dependency_overrides[get_incident_repository] = lambda: repository
    created = client.post("/api/v1/incidents", json=_payload())
    assert created.status_code == 201
    incident_id = created.json()["id"]
    app.dependency_overrides[get_model_provider] = lambda: MockModelProvider()

    response = client.post(f"/api/v1/incidents/{incident_id}/triage")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "storage_unavailable"
    assert error["message"] == "Incident storage is currently unavailable."
    assert "simulated" not in response.text
    assert response.headers["X-Request-ID"] == error["request_id"]
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].id == incident_id
    assert stored[0].triage.status is TriageStatus.UNAVAILABLE
    assert stored[0].triage.result is None


def test_retriage_is_tenant_scoped(app: FastAPI, client: TestClient) -> None:
    created = client.post("/api/v1/incidents", json=_payload())
    incident_id = created.json()["id"]
    app.dependency_overrides[get_model_provider] = lambda: MockModelProvider()
    other_settings = Settings(
        _env_file=None,
        environment="test",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai_test"),
        cors_origins=["http://testserver"],
        local_tenant_id="tenant-b",
    )
    app.dependency_overrides[get_app_settings] = lambda: other_settings

    response = client.post(f"/api/v1/incidents/{incident_id}/triage")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Incident not found."
    app.dependency_overrides.pop(get_app_settings, None)
    detail = client.get(f"/api/v1/incidents/{incident_id}")
    assert detail.status_code == 200
    assert detail.json()["triage"]["status"] == "unavailable"
    assert detail.json()["updated_at"] == created.json()["updated_at"]


def test_available_provider_returns_structured_triage(app: FastAPI, client: TestClient) -> None:
    provider = _StubModelProvider(available=True)
    app.dependency_overrides[get_model_provider] = lambda: provider

    response = client.post("/api/v1/incidents", json=_payload())

    assert response.status_code == 201
    triage = response.json()["triage"]
    assert triage["status"] == "completed"
    assert triage["provider"] == "stub-qwen"
    assert triage["model"] == "qwen-triage-test"
    assert triage["synthetic"] is False
    assert triage["reason"] is None
    assert triage["result"]["incident_category"] == "Performance / Latency"
    assert triage["result"]["severity"] == "HIGH"
    assert triage["result"]["summary"] == (
        "Checkout API latency rose after deployment due to connection pool exhaustion."
    )
    assert triage["result"]["probable_root_causes"] == [
        {
            "cause": "Connection pool exhaustion",
            "evidence": "Logs show pool acquisition timeouts before the latency spike.",
            "confidence": "HIGH",
        }
    ]
    assert triage["result"]["diagnostic_steps"] == ["Inspect pool saturation metrics"]
    assert triage["result"]["recommended_actions"] == [
        "Verify pool limits before changing configuration"
    ]
    assert triage["result"]["missing_information"] == ["Connection pool configuration"]
    assert triage["result"]["escalation_required"] is True
    assert triage["result"]["uncertainty_notes"] == ["The exact deployment change was not supplied"]


def test_synthetic_provider_is_labelled_in_triage_and_model_status(
    app: FastAPI, client: TestClient
) -> None:
    provider = _StubModelProvider(available=True, synthetic=True)
    app.dependency_overrides[get_model_provider] = lambda: provider

    created = client.post("/api/v1/incidents", json=_payload())
    status = client.get("/api/v1/model/status")

    assert created.status_code == 201
    assert created.json()["triage"]["status"] == "completed"
    assert created.json()["triage"]["synthetic"] is True
    assert status.status_code == 200
    assert status.json() == {
        "available": True,
        "provider": "stub-qwen",
        "model": "qwen-triage-test",
        "synthetic": True,
        "reason": None,
    }


def test_provider_failure_is_recorded_without_failing_submission(
    app: FastAPI, client: TestClient
) -> None:
    provider = _StubModelProvider(available=True, fail=True)
    app.dependency_overrides[get_model_provider] = lambda: provider

    response = client.post("/api/v1/incidents", json=_payload())

    assert response.status_code == 201
    triage = response.json()["triage"]
    assert triage["status"] == "failed"
    assert triage["provider"] == "stub-qwen"
    assert triage["synthetic"] is False
    assert triage["result"] is None
    assert triage["reason"] == "The model provider could not complete triage for this incident."


def test_storage_outage_returns_safe_503_envelope(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_incident_repository] = lambda: FailingIncidentRepository()

    responses = [
        client.post("/api/v1/incidents", json=_payload()),
        client.get("/api/v1/incidents"),
        client.get("/api/v1/incidents/some-id"),
        client.post("/api/v1/incidents/some-id/triage"),
    ]

    for response in responses:
        assert response.status_code == 503
        error = response.json()["error"]
        assert error["code"] == "storage_unavailable"
        assert error["message"] == "Incident storage is currently unavailable."
        assert "simulated" not in response.text
        assert response.headers["X-Request-ID"] == error["request_id"]


def test_model_status_reports_unavailable_default(app: FastAPI, client: TestClient) -> None:
    response = client.get("/api/v1/model/status")

    assert response.status_code == 200
    assert response.json() == {
        "available": False,
        "provider": "unavailable",
        "model": None,
        "synthetic": False,
        "reason": "No trained model or verified inference endpoint is configured.",
    }


def test_model_status_reports_injected_available_provider(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_model_provider] = lambda: _StubModelProvider(available=True)

    response = client.get("/api/v1/model/status")

    assert response.status_code == 200
    assert response.json() == {
        "available": True,
        "provider": "stub-qwen",
        "model": "qwen-triage-test",
        "synthetic": False,
        "reason": None,
    }


def test_cors_preflight_allows_incident_post(client: TestClient) -> None:
    response = client.options(
        "/api/v1/incidents",
        headers={
            "Origin": "http://testserver",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://testserver"
    assert "POST" in response.headers["access-control-allow-methods"]
