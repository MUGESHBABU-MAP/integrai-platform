"""Incident submission, listing and detail endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from integrai_api.api.dependencies import get_app_settings, get_incident_service
from integrai_api.core.config import Settings
from integrai_api.schemas.incident import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResponse,
)
from integrai_api.services.incidents import IncidentService

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a technical incident",
)
async def create_incident(
    payload: IncidentCreate,
    settings: Annotated[Settings, Depends(get_app_settings)],
    service: Annotated[IncidentService, Depends(get_incident_service)],
) -> IncidentResponse:
    """Store an incident for the server-resolved local workspace tenant.

    The tenant identifier is never accepted from the client. Model-backed triage
    runs only when an available provider exists; otherwise the stored incident
    records an explicit unavailable or failed triage state.
    """

    return await service.create_incident(tenant_id=settings.local_tenant_id, payload=payload)


@router.get(
    "",
    response_model=IncidentListResponse,
    summary="List incidents",
)
async def list_incidents(
    settings: Annotated[Settings, Depends(get_app_settings)],
    service: Annotated[IncidentService, Depends(get_incident_service)],
) -> IncidentListResponse:
    """List the current workspace tenant's incidents, newest first."""

    return await service.list_incidents(tenant_id=settings.local_tenant_id)


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Get incident details",
)
async def get_incident(
    incident_id: Annotated[str, Path(min_length=1, max_length=128)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    service: Annotated[IncidentService, Depends(get_incident_service)],
) -> IncidentResponse:
    """Return one incident scoped to the current workspace tenant."""

    return await service.get_incident(tenant_id=settings.local_tenant_id, incident_id=incident_id)


@router.post(
    "/{incident_id}/triage",
    response_model=IncidentResponse,
    summary="Re-run triage for an existing incident",
)
async def triage_incident(
    incident_id: Annotated[str, Path(min_length=1, max_length=128)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    service: Annotated[IncidentService, Depends(get_incident_service)],
) -> IncidentResponse:
    """Re-run triage for an existing incident scoped to the workspace tenant."""

    return await service.triage_incident(
        tenant_id=settings.local_tenant_id,
        incident_id=incident_id,
    )
