"""Incident submission, retrieval and triage orchestration."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

from integrai_api.core.errors import AppError, ErrorCode
from integrai_api.core.logging import logger
from integrai_api.providers.model import (
    ModelProvider,
    ModelUnavailableError,
    TriageRequest,
)
from integrai_api.repositories.incidents import IncidentRepository, IncidentStorageError
from integrai_api.schemas.incident import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResponse,
    IncidentStatus,
    StoredIncident,
    TriageState,
    TriageStatus,
)

_UNAVAILABLE_REASON_FALLBACK = "No trained model or verified inference endpoint is configured."
_FAILED_REASON = "The model provider could not complete triage for this incident."


class IncidentService:
    """Coordinate tenant-scoped incident persistence and the model boundary."""

    def __init__(self, repository: IncidentRepository, model_provider: ModelProvider) -> None:
        self._repository = repository
        self._model_provider = model_provider

    async def _run_triage(self, request: TriageRequest) -> TriageState:
        try:
            info = await self._model_provider.status()
        except Exception as exc:
            provider_info = self._model_provider.info
            logger.error(
                "model provider status check failed",
                extra={
                    "event": "model_status_failed",
                    "provider": provider_info.provider,
                    "error_type": type(exc).__name__,
                },
            )
            if isinstance(exc, ModelUnavailableError):
                return TriageState(
                    status=TriageStatus.UNAVAILABLE,
                    provider=provider_info.provider,
                    model=provider_info.model,
                    synthetic=provider_info.synthetic,
                    reason=str(exc) or _UNAVAILABLE_REASON_FALLBACK,
                )
            return TriageState(
                status=TriageStatus.FAILED,
                provider=provider_info.provider,
                model=provider_info.model,
                synthetic=provider_info.synthetic,
                reason=_FAILED_REASON,
            )
        if not info.available:
            return TriageState(
                status=TriageStatus.UNAVAILABLE,
                provider=info.provider,
                model=info.model,
                synthetic=info.synthetic,
                reason=info.reason or _UNAVAILABLE_REASON_FALLBACK,
            )

        if info.model is None:
            return TriageState(
                status=TriageStatus.FAILED,
                provider=info.provider,
                model=None,
                synthetic=info.synthetic,
                reason="The model provider is not fully configured.",
            )

        try:
            result = await self._model_provider.triage(request)
        except ModelUnavailableError as exc:
            return TriageState(
                status=TriageStatus.UNAVAILABLE,
                provider=info.provider,
                model=info.model,
                synthetic=info.synthetic,
                reason=str(exc) or info.reason or _UNAVAILABLE_REASON_FALLBACK,
            )
        except Exception as exc:
            logger.error(
                "incident triage failed",
                extra={
                    "event": "triage_failed",
                    "provider": info.provider,
                    "error_type": type(exc).__name__,
                },
            )
            return TriageState(
                status=TriageStatus.FAILED,
                provider=info.provider,
                model=info.model,
                synthetic=info.synthetic,
                reason=_FAILED_REASON,
            )

        return TriageState(
            status=TriageStatus.COMPLETED,
            provider=info.provider,
            model=info.model,
            synthetic=info.synthetic,
            result=result,
        )

    @staticmethod
    def _storage_unavailable() -> AppError:
        return AppError(
            code=ErrorCode.STORAGE_UNAVAILABLE,
            message="Incident storage is currently unavailable.",
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        )

    @staticmethod
    def _not_found() -> AppError:
        return AppError(
            code=ErrorCode.NOT_FOUND,
            message="Incident not found.",
            status_code=HTTPStatus.NOT_FOUND,
        )

    @staticmethod
    def _request_from_stored(incident: StoredIncident) -> TriageRequest:
        return TriageRequest(
            title=incident.title,
            description=incident.description,
            category=incident.category,
            severity=str(incident.severity),
            service=incident.service,
            environment=incident.environment,
            raw_logs=incident.raw_logs,
        )

    async def create_incident(self, *, tenant_id: str, payload: IncidentCreate) -> IncidentResponse:
        """Store an incident with honest triage state, never blocking on AI availability."""

        now = datetime.now(UTC)
        triage = await self._run_triage(TriageRequest.from_incident(payload))
        incident = StoredIncident(
            id=str(uuid4()),
            tenant_id=tenant_id,
            title=payload.title,
            description=payload.description,
            category=payload.category,
            severity=payload.severity,
            service=payload.service,
            environment=payload.environment,
            raw_logs=payload.raw_logs,
            status=IncidentStatus.OPEN,
            created_at=now,
            updated_at=now,
            triage=triage,
        )
        try:
            stored = await self._repository.create(incident)
        except IncidentStorageError as exc:
            raise self._storage_unavailable() from exc
        return IncidentResponse.from_stored(stored)

    async def list_incidents(self, *, tenant_id: str) -> IncidentListResponse:
        """List the current tenant's incidents, newest first."""

        try:
            stored = await self._repository.list_for_tenant(tenant_id)
        except IncidentStorageError as exc:
            raise self._storage_unavailable() from exc
        items = [IncidentResponse.from_stored(incident) for incident in stored]
        return IncidentListResponse(items=items, total=len(items))

    async def get_incident(self, *, tenant_id: str, incident_id: str) -> IncidentResponse:
        """Return one incident scoped to the current tenant."""

        try:
            stored = await self._repository.get_for_tenant(tenant_id, incident_id)
        except IncidentStorageError as exc:
            raise self._storage_unavailable() from exc
        if stored is None:
            raise self._not_found()
        return IncidentResponse.from_stored(stored)

    async def triage_incident(self, *, tenant_id: str, incident_id: str) -> IncidentResponse:
        """Re-run triage for an existing tenant-owned incident using the current provider."""

        try:
            stored = await self._repository.get_for_tenant(tenant_id, incident_id)
        except IncidentStorageError as exc:
            raise self._storage_unavailable() from exc
        if stored is None:
            raise self._not_found()

        triage = await self._run_triage(self._request_from_stored(stored))
        updated_at = datetime.now(UTC)
        try:
            updated = await self._repository.update_triage(
                tenant_id=tenant_id,
                incident_id=incident_id,
                triage=triage,
                updated_at=updated_at,
            )
        except IncidentStorageError as exc:
            raise self._storage_unavailable() from exc
        if updated is None:
            raise self._not_found()
        return IncidentResponse.from_stored(updated)
