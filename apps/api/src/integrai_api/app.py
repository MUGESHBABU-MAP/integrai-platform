"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from integrai_api import __version__
from integrai_api.api import health, incidents, model
from integrai_api.core.config import Settings, get_settings
from integrai_api.core.errors import register_exception_handlers
from integrai_api.core.logging import configure_logging, logger
from integrai_api.core.middleware import RequestContextMiddleware
from integrai_api.db.mongo import MongoManager
from integrai_api.providers.factory import create_model_provider
from integrai_api.repositories.incidents import MongoIncidentRepository


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an isolated FastAPI application instance."""

    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        mongo = MongoManager(
            uri=resolved_settings.mongodb_uri.get_secret_value(),
            database=resolved_settings.mongodb_database,
            connect_timeout_ms=resolved_settings.mongodb_connect_timeout_ms,
            server_selection_timeout_ms=resolved_settings.mongodb_server_selection_timeout_ms,
        )
        app.state.mongo = mongo
        app.state.incident_repository = MongoIncidentRepository(mongo.database)
        logger.info("application started", extra={"event": "startup"})
        try:
            yield
        finally:
            provider = getattr(app.state, "model_provider", None)
            if provider is not None and hasattr(provider, "aclose"):
                await provider.aclose()
            await mongo.close()
            logger.info("application stopped", extra={"event": "shutdown"})

    docs_enabled = resolved_settings.environment != "production"
    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        description=(
            "IntegrAI backend. Incident workspace is enabled. Model-backed triage is explicit "
            "opt-in: unavailable by default, a dev-only synthetic mock, or a temporary "
            "Kaggle-hosted Qwen endpoint behind the strict response contract."
        ),
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.model_provider = create_model_provider(resolved_settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    # Added last so it wraps CORS handling and every response carries a request ID.
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(incidents.router)
    app.include_router(model.router)

    return app
