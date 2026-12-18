import asyncio
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr
from tests.fakes import (
    FailingIncidentRepository,
    FailingUpdateIncidentRepository,
    InMemoryIncidentRepository,
)

from integrai_api.core.config import Settings
from integrai_api.core.errors import AppError, ErrorCode
from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import (
    ModelProviderInfo,
    ModelUnavailableError,
    TriageRequest,
    UnavailableModelProvider,
)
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
from integrai_api.services.incidents import IncidentService


def _payload() -> IncidentCreate:
    return IncidentCreate(
        title="Checkout API latency spike",
        description="p99 latency rose after the latest deployment and requests are timing out.",
        category="Performance / Latency",
        severity="HIGH",
        service="checkout-api",
        environment="production",
        raw_logs="2026-12-17T09:00:00Z ERROR message processing failed\nretry scheduled",
    )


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


class _AvailableProvider:
    def __init__(self, *, synthetic: bool = False) -> None:
        self.requests: list[TriageRequest] = []
        self._info = ModelProviderInfo(
            provider="local-test-qwen",
            model="qwen-triage-test",
            available=True,
            reason=None,
            synthetic=synthetic,
        )

    @property
    def info(self) -> ModelProviderInfo:
        return self._info

    async def status(self) -> ModelProviderInfo:
        return self._info

    async def triage(self, request: TriageRequest) -> TriageResult:
        self.requests.append(request)
        return _triage_result()

    async def aclose(self) -> None:
        return None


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
    assert response.triage.synthetic is False
    assert response.triage.result is None
    assert response.triage.reason is not None
    assert response.raw_logs == (
        "2026-12-17T09:00:00Z ERROR message processing failed\nretry scheduled"
    )
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].tenant_id == "tenant-local"
    assert stored[0].id == response.id
    assert stored[0].raw_logs == response.raw_logs


def test_available_provider_result_is_validated_and_stored() -> None:
    repository = InMemoryIncidentRepository()
    provider = _AvailableProvider()
    service = IncidentService(repository, provider)

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.COMPLETED
    assert response.triage.provider == "local-test-qwen"
    assert response.triage.model == "qwen-triage-test"
    assert response.triage.synthetic is False
    assert response.triage.reason is None
    assert response.triage.result is not None
    assert response.triage.result.probable_root_causes[0].evidence.startswith("Logs show")
    assert response.triage.result.diagnostic_steps == ["Inspect pool saturation metrics"]
    assert response.triage.result.missing_information == ["Connection pool configuration"]
    assert len(provider.requests) == 1
    assert provider.requests[0].title == "Checkout API latency spike"
    assert provider.requests[0].severity == "HIGH"
    assert provider.requests[0].raw_logs == response.raw_logs


def test_synthetic_provider_metadata_propagates_to_completed_triage() -> None:
    repository = InMemoryIncidentRepository()
    service = IncidentService(repository, _AvailableProvider(synthetic=True))

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.COMPLETED
    assert response.triage.synthetic is True
    assert repository.stored_records()[0].triage.synthetic is True


def test_synthetic_provider_metadata_propagates_to_failed_triage() -> None:
    repository = InMemoryIncidentRepository()
    service = IncidentService(repository, _FailingProvider(synthetic=True))

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is TriageStatus.FAILED
    assert response.triage.synthetic is True
    assert response.triage.result is None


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
    assert response.triage.synthetic is False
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


def _stored_incident(
    *, tenant_id: str = "tenant-local", incident_id: str = "incident-1"
) -> StoredIncident:
    timestamp = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
    return StoredIncident(
        id=incident_id,
        tenant_id=tenant_id,
        title="Checkout API latency spike",
        description="p99 latency rose after the latest deployment and requests are timing out.",
        category="Performance / Latency",
        severity=Severity.HIGH,
        service="checkout-api",
        environment="production",
        raw_logs="2026-12-17T09:00:00Z ERROR message processing failed",
        status=IncidentStatus.OPEN,
        created_at=timestamp,
        updated_at=timestamp,
        triage=TriageState(
            status=TriageStatus.UNAVAILABLE,
            provider="unavailable",
            model=None,
            reason="No trained model or verified inference endpoint is configured.",
        ),
    )


def test_retriage_with_mock_provider_completes_existing_unavailable_incident() -> None:
    repository = InMemoryIncidentRepository()
    original = _stored_incident()
    asyncio.run(repository.create(original))
    service = IncidentService(repository, MockModelProvider())

    response = asyncio.run(
        service.triage_incident(tenant_id="tenant-local", incident_id=original.id)
    )

    assert response.id == original.id
    assert response.title == original.title
    assert response.description == original.description
    assert response.raw_logs == original.raw_logs
    assert response.created_at == original.created_at
    assert response.updated_at > original.updated_at
    assert response.triage.status is TriageStatus.COMPLETED
    assert response.triage.provider == "mock"
    assert response.triage.model == "mock-incident-triage-v1"
    assert response.triage.synthetic is True
    assert response.triage.reason is None
    assert response.triage.result is not None
    assert response.triage.result.probable_root_causes
    assert response.triage.result.diagnostic_steps
    assert response.triage.result.recommended_actions
    assert response.triage.result.missing_information
    assert response.triage.result.uncertainty_notes
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].id == original.id
    assert stored[0].triage == response.triage
    assert stored[0].updated_at == response.updated_at


def test_retriage_builds_request_from_stored_incident_data() -> None:
    repository = InMemoryIncidentRepository()
    original = _stored_incident()
    asyncio.run(repository.create(original))
    provider = _AvailableProvider()
    service = IncidentService(repository, provider)

    asyncio.run(service.triage_incident(tenant_id="tenant-local", incident_id=original.id))

    assert len(provider.requests) == 1
    request = provider.requests[0]
    assert request.title == original.title
    assert request.description == original.description
    assert request.category == original.category
    assert request.severity == "HIGH"
    assert request.service == original.service
    assert request.environment == original.environment
    assert request.raw_logs == original.raw_logs


def test_retriage_with_unavailable_provider_records_unavailable_state() -> None:
    repository = InMemoryIncidentRepository()
    original = _stored_incident()
    asyncio.run(repository.create(original))
    service = IncidentService(repository, UnavailableModelProvider())

    response = asyncio.run(
        service.triage_incident(tenant_id="tenant-local", incident_id=original.id)
    )

    assert response.triage.status is TriageStatus.UNAVAILABLE
    assert response.triage.provider == "unavailable"
    assert response.triage.model is None
    assert response.triage.synthetic is False
    assert response.triage.result is None
    assert "No trained model" in (response.triage.reason or "")
    assert len(repository.stored_records()) == 1


def test_retriage_provider_failure_keeps_existing_incident_without_mock_fallback() -> None:
    repository = InMemoryIncidentRepository()
    original = _stored_incident()
    asyncio.run(repository.create(original))
    service = IncidentService(repository, _FailingProvider())

    response = asyncio.run(
        service.triage_incident(tenant_id="tenant-local", incident_id=original.id)
    )

    assert response.triage.status is TriageStatus.FAILED
    assert response.triage.provider == "local-test-qwen"
    assert response.triage.synthetic is False
    assert response.triage.result is None
    assert response.triage.reason == (
        "The model provider could not complete triage for this incident."
    )
    assert "secret token" not in (response.triage.reason or "")
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].id == original.id
    assert stored[0].title == original.title
    assert stored[0].raw_logs == original.raw_logs
    assert stored[0].triage.status is TriageStatus.FAILED


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_reason"),
    [
        (
            ModelUnavailableError("The model endpoint is unreachable."),
            TriageStatus.UNAVAILABLE,
            "The model endpoint is unreachable.",
        ),
        (
            RuntimeError("status failure with secret token=do-not-log"),
            TriageStatus.FAILED,
            "The model provider could not complete triage for this incident.",
        ),
    ],
)
def test_status_check_failure_stores_honest_triage_without_failing_submission(
    error: Exception, expected_status: TriageStatus, expected_reason: str
) -> None:
    class _StatusFailingProvider(_AvailableProvider):
        async def status(self) -> ModelProviderInfo:
            raise error

    repository = InMemoryIncidentRepository()
    provider = _StatusFailingProvider()
    service = IncidentService(repository, provider)

    response = asyncio.run(service.create_incident(tenant_id="tenant-local", payload=_payload()))

    assert response.triage.status is expected_status
    assert response.triage.provider == "local-test-qwen"
    assert response.triage.model == "qwen-triage-test"
    assert response.triage.synthetic is False
    assert response.triage.result is None
    assert response.triage.reason == expected_reason
    assert "secret token" not in (response.triage.reason or "")
    assert provider.requests == []
    assert len(repository.stored_records()) == 1


def test_retriage_missing_incident_returns_not_found_app_error() -> None:
    service = IncidentService(InMemoryIncidentRepository(), MockModelProvider())

    with pytest.raises(AppError) as error:
        asyncio.run(service.triage_incident(tenant_id="tenant-local", incident_id="missing"))

    assert error.value.status_code == 404
    assert error.value.code is ErrorCode.NOT_FOUND
    assert error.value.message == "Incident not found."


def test_retriage_storage_failures_map_to_safe_503_app_error() -> None:
    failing_service = IncidentService(FailingIncidentRepository(), MockModelProvider())

    with pytest.raises(AppError) as load_error:
        asyncio.run(
            failing_service.triage_incident(tenant_id="tenant-local", incident_id="incident-1")
        )
    assert load_error.value.status_code == 503
    assert load_error.value.code is ErrorCode.STORAGE_UNAVAILABLE
    assert "simulated" not in load_error.value.message

    repository = FailingUpdateIncidentRepository()
    original = _stored_incident()
    asyncio.run(repository.create(original))
    service = IncidentService(repository, MockModelProvider())

    with pytest.raises(AppError) as update_error:
        asyncio.run(service.triage_incident(tenant_id="tenant-local", incident_id=original.id))
    assert update_error.value.status_code == 503
    assert update_error.value.code is ErrorCode.STORAGE_UNAVAILABLE
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].triage == original.triage
    assert stored[0].updated_at == original.updated_at


def test_retriage_preserves_tenant_isolation() -> None:
    repository = InMemoryIncidentRepository()
    original = _stored_incident(tenant_id="tenant-a")
    asyncio.run(repository.create(original))
    provider = _AvailableProvider()
    service = IncidentService(repository, provider)

    with pytest.raises(AppError) as error:
        asyncio.run(service.triage_incident(tenant_id="tenant-b", incident_id=original.id))

    assert error.value.status_code == 404
    assert error.value.code is ErrorCode.NOT_FOUND
    assert provider.requests == []
    stored = repository.stored_records()
    assert len(stored) == 1
    assert stored[0].tenant_id == "tenant-a"
    assert stored[0].triage == original.triage


def test_local_tenant_setting_is_validated_and_defaulted() -> None:
    uri = SecretStr("mongodb://localhost:27017/integrai")

    assert Settings(_env_file=None, mongodb_uri=uri).local_tenant_id == "local-dev"
    assert (
        Settings(_env_file=None, mongodb_uri=uri, local_tenant_id="team-123").local_tenant_id
        == "team-123"
    )
    with pytest.raises(ValueError):
        Settings(_env_file=None, mongodb_uri=uri, local_tenant_id="UPPERCASE NOT ALLOWED")
