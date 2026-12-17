import logging
import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from integrai_api.api.dependencies import get_incident_repository
from integrai_api.app import create_app
from integrai_api.core.config import Settings
from tests.fakes import InMemoryIncidentRepository

TEST_MONGODB_URI = "mongodb://integrai_app:local-test-password@localhost:27017/integrai_test?authSource=integrai_test"


@pytest.fixture(autouse=True)
def _isolate_process_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Prevent tests from inheriting local INTEGRAI_* variables or leaking log handlers."""

    for key in list(os.environ):
        if key.startswith("INTEGRAI_") and not key.startswith("INTEGRAI_TEST_"):
            monkeypatch.delenv(key, raising=False)

    root_logger = logging.getLogger()
    original_handlers = root_logger.handlers.copy()
    original_level = root_logger.level
    original_access_disabled = logging.getLogger("uvicorn.access").disabled
    yield
    root_logger.handlers.clear()
    root_logger.handlers.extend(original_handlers)
    root_logger.setLevel(original_level)
    logging.getLogger("uvicorn.access").disabled = original_access_disabled


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        log_level="INFO",
        mongodb_uri=SecretStr(TEST_MONGODB_URI),
        mongodb_database="integrai_test",
        cors_origins=["http://testserver"],
    )


@pytest.fixture
def fake_incident_repository() -> InMemoryIncidentRepository:
    return InMemoryIncidentRepository()


@pytest.fixture
def app(test_settings: Settings, fake_incident_repository: InMemoryIncidentRepository) -> FastAPI:
    application = create_app(test_settings)
    application.dependency_overrides[get_incident_repository] = lambda: fake_incident_repository
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
