import asyncio

import pytest
from pydantic import SecretStr
from tests.fakes import FailingIncidentRepository, InMemoryIncidentRepository

from integrai_api.core.config import Settings
from integrai_api.core.errors import AppError, ErrorCode
from integrai_api.providers.model import (
    ModelProviderInfo,
    ModelUnavailableError,
    TriageRequest,
    UnavailableModelProvider,
)
from integrai_api.schemas.incident import (
    Confidence,
    IncidentCreate,
    ProbableRootCause,
    TriageResult,
    TriageStatus,
)
from integrai_api.services.incidents import IncidentService


def _payload() -> IncidentCreate:
    return IncidentCreate(
        title="Checkout API latency spike",
        description="p99 latency rose after the latest deployment and requests are timing out.",
        category="Performance / Latency",
        severity="HIGH",
        service="checkout-api",
        environment="production",
    )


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


class _AvailableProvider:
    def __init__(self) -> None:
        self.requests: list[TriageRequest] = []
        self._info = ModelProviderInfo(
            provider="local-test-qwen",
            model="qwen-triage-test",
            available=True,
            reason=None,
        )

    @property
    def info(self) -> ModelProviderInfo:
        return self._info

    async def triage(self, request: TriageRequest) -> TriageResult:
        self.requests.append(request)
        return _triage_result()


class _UnavailableRaisingProvider(_AvailableProvider):
    async def triage(self, request: TriageRequest) -> TriageResult:
        del request
        raise ModelUnavailableError("Provider endpoint is not configured.")


class _FailingProvider(_AvailableProvider):
    async def triage(self, request: TriageRequest) -> TriageResult:
        del request
        raise RuntimeError("upstream socket closed with secret token=do-not-log")


def test_unavailable_default_stores_incident_with_honest_triage_state() -> None:
    repository = InMemoryIncidentRepository()
    service = IncidentService(repository, UnavailableModelProvider())

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.status == "open"
    assert response.triage.status is TriageStatus.UNAVAILABLE
    assert response.triage.provider == "unavailable"
    assert response.triage.model is None
    assert response.triage.result is None
    assert response.triage.reason is not None
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].tenant_id == "tenant-local"
    assert stored[0].id == response.id


def test_available_provider_result_is_validated_and_stored() -> None:
    repository = InMemoryIncidentRepository()
    provider = _AvailableProvider()
    service = IncidentService(repository, provider)

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.COMPLETED
    assert response.triage.provider == "local-test-qwen"
    assert response.triage.model == "qwen-triage-test"
    assert response.triage.reason is None
    assert response.triage.result is not None
    assert response.triage.result.probable_root_causes[0].evidence.startswith("Logs show")
    assert response.triage.result.diagnostic_steps == ["Inspect pool saturation metrics"]
    assert response.triage.result.missing_information == ["Connection pool configuration"]
    assert len(provider.requests) == 1
    assert provider.requests[0].title == "Checkout API latency spike"
    assert provider.requests[0].severity == "HIGH"


def test_provider_that_became_unavailable_is_recorded_as_unavailable() -> None:
    repository = InMemoryIncidentRepository()
    service = IncidentService(repository, _UnavailableRaisingProvider())

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.UNAVAILABLE
    assert response.triage.result is None
    assert response.triage.reason == "Provider endpoint is not configured."


def test_provider_failure_does_not_lose_the_incident() -> None:
    repository = InMemoryIncidentRepository()
    service = IncidentService(repository, _FailingProvider())

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.FAILED
    assert response.triage.result is None
    assert (
        response.triage.reason == "The model provider could not complete triage for this incident."
    )
    assert "secret token" not in (response.triage.reason or "")
    assert len(repository.stored_records()) == 1


def test_storage_failures_map_to_safe_503_app_error() -> None:
    service = IncidentService(FailingIncidentRepository(), UnavailableModelProvider())

    with pytest.raises(AppError) as create_error:
        asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))
    assert create_error.value.status_code == 503
    assert create_error.value.code is ErrorCode.STORAGE_UNAVAILABLE
    assert "simulated" not in create_error.value.message

    with pytest.raises(AppError) as list_error:
        asyncio.run(service.list_incidents(tenant_id="tenant-local"))
    assert list_error.value.status_code == 503

    with pytest.raises(AppError) as get_error:
        asyncio.run(service.get_incident(tenant_id="tenant-local", incident_id="missing"))
    assert get_error.value.status_code == 503


def test_missing_incident_returns_not_found_app_error() -> None:
    service = IncidentService(InMemoryIncidentRepository(), UnavailableModelProvider())

    with pytest.raises(AppError) as error:
        asyncio.run(service.get_incident(tenant_id="tenant-local", incident_id="missing"))

    assert error.value.status_code == 404
    assert error.value.code is ErrorCode.NOT_FOUND
    assert error.value.message == "Incident not found."


def test_local_tenant_setting_is_validated_and_defaulted() -> None:
    uri = SecretStr("mongodb://localhost:27017/integrai")

    assert Settings(_env_file=None, mongodb_uri=uri).local_tenant_id == "local-dev"
    assert (
        Settings(_env_file=None, mongodb_uri=uri, local_tenant_id="team-123").local_tenant_id
        == "team-123"
    )
    with pytest.raises(ValueError):
        Settings(_env_file=None, mongodb_uri=uri, local_tenant_id="UPPERCASE NOT ALLOWED")
