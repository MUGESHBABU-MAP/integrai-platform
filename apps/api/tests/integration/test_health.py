from fastapi import FastAPI
from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from integrai_api.api.dependencies import get_mongo_manager


class _StubMongoManager:
    """Test double that reports MongoDB availability without network access."""

    def __init__(self, *, available: bool) -> None:
        self._available = available

    async def ping(self) -> None:
        if not self._available:
            raise PyMongoError("simulated MongoDB outage")


def _override_mongo(app: FastAPI, *, available: bool) -> None:
    stub_mongo = _StubMongoManager(available=available)
    app.dependency_overrides[get_mongo_manager] = lambda: stub_mongo


def test_liveness_reports_process_status(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "status": "ok",
        "service": "integrai-api",
        "version": "0.1.0",
    }
    assert response.headers["X-Request-ID"]


def test_readiness_reports_ready_when_mongodb_responds(app: FastAPI, client: TestClient) -> None:
    _override_mongo(app, available=True)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"mongodb": "ok"}}
    assert response.headers["X-Request-ID"]


def test_readiness_reports_unavailable_when_mongodb_ping_fails(
    app: FastAPI, client: TestClient
) -> None:
    _override_mongo(app, available=False)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"mongodb": "unavailable"},
    }
    assert response.headers["X-Request-ID"]


def test_cors_allows_configured_origin_and_exposes_request_id(client: TestClient) -> None:
    response = client.get("/health/live", headers={"Origin": "http://testserver"})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://testserver"
    assert "X-Request-ID" in response.headers["access-control-expose-headers"]


def test_cors_does_not_allow_unconfigured_origin(client: TestClient) -> None:
    response = client.get("/health/live", headers={"Origin": "http://untrusted.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
