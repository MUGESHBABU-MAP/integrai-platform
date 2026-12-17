"""FastAPI dependency providers."""

from typing import Annotated, cast

from fastapi import Depends, Request

from integrai_api.core.config import Settings
from integrai_api.db.mongo import MongoManager
from integrai_api.providers.model import ModelProvider
from integrai_api.repositories.incidents import IncidentRepository
from integrai_api.services.incidents import IncidentService


def get_mongo_manager(request: Request) -> MongoManager:
    """Return the MongoDB manager created during application startup."""

    manager: object = getattr(request.app.state, "mongo", None)
    if not isinstance(manager, MongoManager):
        raise RuntimeError("MongoDB manager has not been initialised.")
    return manager


def get_app_settings(request: Request) -> Settings:
    """Return the validated settings attached to the running application."""

    settings: object = getattr(request.app.state, "settings", None)
    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings have not been initialised.")
    return settings


def get_incident_repository(request: Request) -> IncidentRepository:
    """Return the incident repository attached to the running application."""

    repository: object = getattr(request.app.state, "incident_repository", None)
    if repository is None:
        raise RuntimeError("Incident repository has not been initialised.")
    return cast(IncidentRepository, repository)


def get_model_provider(request: Request) -> ModelProvider:
    """Return the configured model provider boundary."""

    provider: object = getattr(request.app.state, "model_provider", None)
    if provider is None:
        raise RuntimeError("Model provider has not been initialised.")
    return cast(ModelProvider, provider)


def get_incident_service(
    repository: Annotated[IncidentRepository, Depends(get_incident_repository)],
    provider: Annotated[ModelProvider, Depends(get_model_provider)],
) -> IncidentService:
    """Build the incident service for one request."""

    return IncidentService(repository=repository, model_provider=provider)
