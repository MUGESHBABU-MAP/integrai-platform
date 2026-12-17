from http import HTTPStatus
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from integrai_api.core.errors import AppError, ErrorCode


def _register_error_test_routes(app: FastAPI) -> None:
    @app.get("/_test/app-error")
    async def raise_app_error() -> None:
        raise AppError(
            code=ErrorCode.APP_ERROR,
            message="A safe application error.",
            status_code=HTTPStatus.CONFLICT,
            details=[{"field": "example", "reason": "conflict"}],
        )

    @app.get("/_test/http-error")
    async def raise_http_error() -> None:
        raise HTTPException(status_code=HTTPStatus.FORBIDDEN, detail="internal detail")

    @app.get("/_test/unhandled")
    async def raise_unhandled_error() -> None:
        raise RuntimeError("database password=must-not-leak")

    @app.get("/_test/validate")
    async def validate_count(count: int) -> dict[str, int]:
        return {"count": count}


def test_app_error_returns_public_envelope_with_matching_request_id(
    app: FastAPI, client: TestClient
) -> None:
    _register_error_test_routes(app)

    response = client.get("/_test/app-error")

    assert response.status_code == 409
    payload = response.json()
    assert payload["error"]["code"] == "app_error"
    assert payload["error"]["message"] == "A safe application error."
    assert payload["error"]["details"] == [{"field": "example", "reason": "conflict"}]
    request_id = payload["error"]["request_id"]
    UUID(request_id)
    assert response.headers["X-Request-ID"] == request_id


def test_unknown_route_returns_not_found_envelope(app: FastAPI, client: TestClient) -> None:
    _register_error_test_routes(app)

    response = client.get("/does-not-exist")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "not_found"
    assert payload["error"]["message"] == "The requested resource was not found."
    assert response.headers["X-Request-ID"] == payload["error"]["request_id"]


def test_method_not_allowed_returns_safe_envelope_and_allow_header(
    app: FastAPI, client: TestClient
) -> None:
    _register_error_test_routes(app)

    response = client.post("/health/live")

    assert response.status_code == 405
    payload = response.json()
    assert payload["error"]["code"] == "method_not_allowed"
    assert "GET" in response.headers["allow"]
    assert response.headers["X-Request-ID"] == payload["error"]["request_id"]


def test_framework_http_exception_detail_is_not_exposed(app: FastAPI, client: TestClient) -> None:
    _register_error_test_routes(app)

    response = client.get("/_test/http-error")

    assert response.status_code == 403
    payload = response.json()
    assert payload["error"]["code"] == "http_error"
    assert payload["error"]["message"] == "Forbidden"
    assert "internal detail" not in response.text


def test_validation_errors_are_normalised_without_raw_input(
    app: FastAPI, client: TestClient
) -> None:
    _register_error_test_routes(app)

    response = client.get("/_test/validate", params={"count": "not-an-integer"})

    assert response.status_code == 422
    payload = response.json()
    error = payload["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Request validation failed."
    assert error["details"][0]["location"] == ["query", "count"]
    assert error["details"][0]["type"] == "int_parsing"
    assert "not-an-integer" not in response.text
    assert response.headers["X-Request-ID"] == error["request_id"]


def test_unhandled_exception_returns_safe_internal_error(app: FastAPI, client: TestClient) -> None:
    _register_error_test_routes(app)

    response = client.get("/_test/unhandled")

    assert response.status_code == 500
    payload = response.json()
    assert payload["error"]["code"] == "internal_error"
    assert payload["error"]["message"] == "An unexpected error occurred."
    assert "must-not-leak" not in response.text
    assert response.headers["X-Request-ID"] == payload["error"]["request_id"]
    UUID(payload["error"]["request_id"])
