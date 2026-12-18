import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from tests.fakes import InMemoryIncidentRepository

from integrai_api.api.dependencies import get_incident_repository, get_model_provider
from integrai_api.app import create_app
from integrai_api.core.config import Settings
from integrai_api.providers.factory import create_model_provider
from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import (
    ModelProviderError,
    ModelResponseError,
    ModelUnavailableError,
    TriageRequest,
)
from integrai_api.providers.qwen import QwenModelProvider
from integrai_api.schemas.incident import TriageResult

_EXPECTED_FIELDS = {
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

_REQUEST = TriageRequest(
    title="Checkout API latency spike",
    description="p99 latency rose after the latest deployment and requests are timing out.",
    category="Performance / Latency",
    severity="HIGH",
    service="checkout-api",
    environment="production",
    raw_logs="2026-12-17T09:00:00Z ERROR message processing failed",
)

_API_KEY = "test-qwen-bearer-token-not-real"


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "environment": "test",
        "model_provider": "qwen",
        "qwen_base_url": "https://temporary-tunnel.example.test/",
        "qwen_api_key": SecretStr(_API_KEY),
        "qwen_expected_adapter": "adapter-metadata-id",
        "qwen_timeout_seconds": 30.0,
        "qwen_health_timeout_seconds": 2.0,
        "mongodb_uri": SecretStr("mongodb://localhost:27017/integrai_test"),
        "mongodb_database": "integrai_test",
        "cors_origins": ["http://testserver"],
    }
    values.update(overrides)
    return Settings(**values)


def _valid_output_payload() -> dict[str, Any]:
    return {
        "incident_category": "Performance / Latency",
        "severity": "HIGH",
        "summary": "Checkout latency rose after deployment due to connection pool exhaustion.",
        "probable_root_causes": [
            {
                "cause": "Connection pool exhaustion",
                "evidence": "Logs show pool acquisition timeouts before the latency spike.",
                "confidence": "HIGH",
            }
        ],
        "diagnostic_steps": ["Inspect pool saturation metrics"],
        "recommended_actions": ["Verify pool limits before changing configuration"],
        "missing_information": ["Connection pool configuration"],
        "escalation_required": True,
        "uncertainty_notes": ["The exact deployment change was not supplied"],
    }


def _metadata(**overrides: Any) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "model": "Qwen/Qwen3.5-2B",
        "model_revision": "15852e8c16360a2fea060d615a32b45270f8a8fc",
        "adapter": "adapter-metadata-id",
        "hit_max_new_tokens": False,
    }
    metadata.update(overrides)
    return metadata


def _predict_body(
    raw_output: Any = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "raw_output": (
            raw_output if raw_output is not None else json.dumps(_valid_output_payload())
        ),
        "metadata": metadata if metadata is not None else _metadata(),
    }


Handler = Callable[[httpx2.Request], Awaitable[httpx2.Response]]


@asynccontextmanager
async def _provider(
    handler: Handler,
    *,
    settings: Settings | None = None,
) -> AsyncIterator[tuple[QwenModelProvider, list[httpx2.Request]]]:
    recorded: list[httpx2.Request] = []

    async def recording_handler(request: httpx2.Request) -> httpx2.Response:
        recorded.append(request)
        return await handler(request)

    transport = httpx2.MockTransport(recording_handler)
    async with httpx2.AsyncClient(transport=transport, follow_redirects=False) as client:
        yield QwenModelProvider(settings or _settings(), client=client), recorded


def _run_status(handler: Handler) -> tuple[Any, list[httpx2.Request]]:
    async def run() -> tuple[Any, list[httpx2.Request]]:
        async with _provider(handler) as (provider, recorded):
            return await provider.status(), recorded

    return asyncio.run(run())


def _run_triage(
    handler: Handler, *, request: TriageRequest = _REQUEST
) -> tuple[TriageResult, list[httpx2.Request]]:
    async def run() -> tuple[TriageResult, list[httpx2.Request]]:
        async with _provider(handler) as (provider, recorded):
            return await provider.triage(request), recorded

    return asyncio.run(run())


def test_qwen_status_probes_protected_health_endpoint_with_bounded_timeout() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://temporary-tunnel.example.test/health"
        assert request.headers["authorization"] == f"Bearer {_API_KEY}"
        assert request.headers["accept"] == "application/json"
        return httpx2.Response(200, json={"status": "ok", "extra_health_field": "tolerated"})

    info, recorded = _run_status(handler)

    assert len(recorded) == 1
    assert info.available is True
    assert info.provider == "qwen"
    assert info.model == "Qwen/Qwen3.5-2B"
    assert info.synthetic is False
    assert info.reason is None


def test_qwen_triage_posts_exact_incident_context_and_returns_validated_result() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://temporary-tunnel.example.test/predict"
        assert request.headers["authorization"] == f"Bearer {_API_KEY}"
        assert request.headers["accept"] == "application/json"
        assert request.headers["content-type"] == "application/json"
        assert json.loads(request.content) == {
            "title": _REQUEST.title,
            "description": _REQUEST.description,
            "category": _REQUEST.category,
            "severity": _REQUEST.severity,
            "service": _REQUEST.service,
            "environment": _REQUEST.environment,
            "raw_logs": _REQUEST.raw_logs,
        }
        return httpx2.Response(200, json=_predict_body())

    result, recorded = _run_triage(handler)

    assert len(recorded) == 1
    assert isinstance(result, TriageResult)
    assert set(result.model_dump()) == _EXPECTED_FIELDS
    assert result.incident_category == "Performance / Latency"
    assert result.severity.value == "HIGH"
    assert result.escalation_required is True


def test_qwen_triage_accepts_single_json_fence_from_model_output() -> None:
    fenced = "```json\n" + json.dumps(_valid_output_payload()) + "\n```"

    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(200, json=_predict_body(raw_output=fenced))

    result, _ = _run_triage(handler)

    assert result.severity.value == "HIGH"


@pytest.mark.parametrize(
    "metadata_overrides",
    [
        {"model": "different/model"},
        {"model_revision": "0000000000000000000000000000000000000000"},
        {"adapter": "different-adapter"},
    ],
)
def test_qwen_rejects_predict_metadata_mismatch(metadata_overrides: dict[str, Any]) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(200, json=_predict_body(metadata=_metadata(**metadata_overrides)))

    with pytest.raises(ModelResponseError, match="metadata") as error:
        _run_triage(handler)

    assert _API_KEY not in str(error.value)


def test_qwen_rejects_truncated_predict_output() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(
            200,
            json=_predict_body(metadata=_metadata(hit_max_new_tokens=True)),
        )

    with pytest.raises(ModelResponseError, match="truncated"):
        _run_triage(handler)


def _predict_response_without_content_length(
    *, status_code: int = 200, text: str | None = None, json_body: Any = None
) -> httpx2.Response:
    if text is not None:
        return httpx2.Response(status_code, text=text)
    return httpx2.Response(status_code, json=json_body)


@pytest.mark.parametrize(
    "response",
    [
        _predict_response_without_content_length(text="not json"),
        _predict_response_without_content_length(text="[]"),
        _predict_response_without_content_length(text="null"),
        _predict_response_without_content_length(json_body={"raw_output": "{}"}),
        _predict_response_without_content_length(json_body={"metadata": _metadata()}),
        _predict_response_without_content_length(
            json_body={**_predict_body(), "extra_field": "forbidden"}
        ),
        _predict_response_without_content_length(
            json_body=_predict_body(metadata={**_metadata(), "extra": "forbidden"})
        ),
        _predict_response_without_content_length(
            json_body=_predict_body(
                metadata={
                    "model": "Qwen/Qwen3.5-2B",
                    "model_revision": "15852e8c16360a2fea060d615a32b45270f8a8fc",
                    "adapter": "adapter-metadata-id",
                }
            )
        ),
        _predict_response_without_content_length(
            json_body=_predict_body(metadata=_metadata(hit_max_new_tokens="false"))
        ),
        _predict_response_without_content_length(
            json_body=_predict_body(metadata=_metadata(hit_max_new_tokens=0))
        ),
        _predict_response_without_content_length(
            json_body=_predict_body(raw_output={"not": "a string"})
        ),
        _predict_response_without_content_length(
            text='{"raw_output": "a", "raw_output": "b", "metadata": '
            + json.dumps(_metadata())
            + "}"
        ),
        _predict_response_without_content_length(
            text='{"raw_output": "{}", "metadata": {"model": "Qwen/Qwen3.5-2B", '
            '"model_revision": "15852e8c16360a2fea060d615a32b45270f8a8fc", '
            '"adapter": "adapter-metadata-id", "hit_max_new_tokens": NaN}}'
        ),
    ],
)
def test_qwen_rejects_invalid_predict_response_envelopes(response: httpx2.Response) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return response

    with pytest.raises(ModelResponseError, match="invalid response") as error:
        _run_triage(handler)

    assert "do-not-leak-upstream-body" not in str(error.value)
    assert _API_KEY not in str(error.value)


@pytest.mark.parametrize(
    "raw_output",
    [
        "",
        "Here is the result: " + json.dumps(_valid_output_payload()),
        json.dumps(_valid_output_payload()) + " trailing prose",
        "```json\n" + json.dumps(_valid_output_payload()) + "\n```\n"
        "```json\n" + json.dumps(_valid_output_payload()) + "\n```",
        "```python\n" + json.dumps(_valid_output_payload()) + "\n```",
        json.dumps({**_valid_output_payload(), "extra_field": "forbidden"}),
        json.dumps(
            {key: value for key, value in _valid_output_payload().items() if key != "summary"}
        ),
        json.dumps({**_valid_output_payload(), "probable_root_causes": []}),
        json.dumps({**_valid_output_payload(), "severity": "SEVERE"}),
        json.dumps({**_valid_output_payload(), "escalation_required": "true"}),
    ],
)
def test_qwen_rejects_invalid_strict_model_output(raw_output: str) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(200, json=_predict_body(raw_output=raw_output))

    with pytest.raises(ModelResponseError, match="contract") as error:
        _run_triage(handler)

    if raw_output:
        assert raw_output not in str(error.value)


@pytest.mark.parametrize(
    ("status_code", "reason_fragment"),
    [
        (401, "credentials"),
        (403, "credentials"),
        (503, "HTTP 503"),
    ],
)
def test_qwen_status_reports_unavailable_for_auth_failure_and_non_200(
    status_code: int, reason_fragment: str
) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(status_code, text="upstream-secret-body")

    info, _ = _run_status(handler)

    assert info.available is False
    assert info.provider == "qwen"
    assert info.model == "Qwen/Qwen3.5-2B"
    assert info.synthetic is False
    assert info.reason is not None
    assert reason_fragment in info.reason
    assert "upstream-secret-body" not in info.reason
    assert _API_KEY not in info.reason


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, text="not json"),
        httpx2.Response(200, text="[]"),
        httpx2.Response(200, json={"status": "degraded"}),
        httpx2.Response(200, json={"ok": True}),
    ],
)
def test_qwen_status_rejects_invalid_health_responses(response: httpx2.Response) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return response

    info, _ = _run_status(handler)

    assert info.available is False
    assert info.reason == "The model endpoint returned an invalid health response."


def test_qwen_status_reports_timeout_and_transport_failures_safely() -> None:
    async def timeout_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("simulated timeout", request=request)

    async def connect_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("simulated connection failure", request=request)

    async def http_error_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.HTTPError("simulated generic http failure")

    timeout_info, _ = _run_status(timeout_handler)
    connect_info, _ = _run_status(connect_handler)
    http_error_info, _ = _run_status(http_error_handler)

    assert timeout_info.available is False
    assert timeout_info.reason == "The model endpoint timed out during its health check."
    assert connect_info.available is False
    assert connect_info.reason == "The model endpoint is unreachable."
    assert http_error_info.available is False
    assert http_error_info.reason == "The model endpoint health check could not be completed."
    for info in (timeout_info, connect_info, http_error_info):
        assert _API_KEY not in (info.reason or "")


@pytest.mark.parametrize(
    "status_code",
    [401, 403, 404, 408, 425, 429, 500, 502, 503],
)
def test_qwen_triage_maps_unavailable_http_statuses(status_code: int) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(status_code, text="do-not-leak-upstream-body")

    with pytest.raises(ModelUnavailableError) as error:
        _run_triage(handler)

    message = str(error.value)
    assert "do-not-leak-upstream-body" not in message
    assert _API_KEY not in message
    assert "temporary-tunnel.example.test" not in message


@pytest.mark.parametrize("status_code", [400, 409, 422])
def test_qwen_triage_maps_other_client_errors_to_provider_error(status_code: int) -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(status_code, text="do-not-leak-upstream-body")

    with pytest.raises(ModelProviderError) as error:
        _run_triage(handler)

    assert not isinstance(error.value, ModelUnavailableError)
    assert "do-not-leak-upstream-body" not in str(error.value)


def test_qwen_triage_maps_transport_and_timeout_errors_safely() -> None:
    async def timeout_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("simulated timeout", request=request)

    async def connect_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("simulated connection failure", request=request)

    async def http_error_handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.HTTPError("simulated generic http failure")

    with pytest.raises(ModelUnavailableError, match="timed out"):
        _run_triage(timeout_handler)
    with pytest.raises(ModelUnavailableError, match="unreachable"):
        _run_triage(connect_handler)
    with pytest.raises(ModelProviderError) as error:
        _run_triage(http_error_handler)
    assert not isinstance(error.value, ModelUnavailableError)


def test_qwen_provider_aclose_closes_only_provider_owned_clients() -> None:
    async def run() -> tuple[bool, bool]:
        injected_transport = httpx2.MockTransport(
            lambda request: httpx2.Response(200, json={"status": "ok"})
        )
        injected_client = httpx2.AsyncClient(transport=injected_transport)
        injected_provider = QwenModelProvider(_settings(), client=injected_client)
        await injected_provider.aclose()
        injected_closed = injected_client.is_closed
        await injected_client.aclose()

        owned_provider = QwenModelProvider(_settings())
        await owned_provider.aclose()
        return injected_closed, owned_provider._client.is_closed

    injected_closed, owned_closed = asyncio.run(run())

    assert injected_closed is False
    assert owned_closed is True


def test_provider_factory_selects_qwen_with_injected_client_and_never_mock() -> None:
    recorded: list[httpx2.Request] = []

    async def handler(request: httpx2.Request) -> httpx2.Response:
        recorded.append(request)
        return httpx2.Response(
            400,
            text="upstream-failure-body",
        )

    async def run() -> None:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
            provider = create_model_provider(_settings(), http_client=client)
            assert isinstance(provider, QwenModelProvider)
            assert not isinstance(provider, MockModelProvider)
            assert provider.info.provider == "qwen"
            assert provider.info.synthetic is False
            with pytest.raises(ModelProviderError):
                await provider.triage(_REQUEST)

    asyncio.run(run())

    assert len(recorded) == 1
    assert str(recorded[0].url) == "https://temporary-tunnel.example.test/predict"


def test_qwen_provider_initialisation_requires_complete_runtime_configuration() -> None:
    settings = _settings()
    constructed = Settings.model_construct(
        model_provider="qwen",
        qwen_base_url=None,
        qwen_api_key=settings.qwen_api_key,
        qwen_expected_adapter=settings.qwen_expected_adapter,
    )
    with pytest.raises(ValueError, match="INTEGRAI_QWEN_BASE_URL"):
        QwenModelProvider(constructed)

    no_key = Settings.model_construct(
        model_provider="qwen",
        qwen_base_url=settings.qwen_base_url,
        qwen_api_key=None,
        qwen_expected_adapter=settings.qwen_expected_adapter,
    )
    with pytest.raises(ValueError, match="INTEGRAI_QWEN_API_KEY"):
        QwenModelProvider(no_key)

    no_adapter = Settings.model_construct(
        model_provider="qwen",
        qwen_base_url=settings.qwen_base_url,
        qwen_api_key=settings.qwen_api_key,
        qwen_expected_adapter=None,
    )
    with pytest.raises(ValueError, match="INTEGRAI_QWEN_EXPECTED_ADAPTER"):
        QwenModelProvider(no_adapter)


def test_live_model_status_endpoint_uses_qwen_health_probe() -> None:
    async def run() -> tuple[dict[str, Any], list[httpx2.Request]]:
        recorded: list[httpx2.Request] = []

        async def handler(request: httpx2.Request) -> httpx2.Response:
            recorded.append(request)
            return httpx2.Response(503, text="do-not-leak-upstream-body")

        async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
            provider = QwenModelProvider(_settings(), client=client)
            application = create_app(_settings(model_provider="unavailable"))
            application.dependency_overrides[get_model_provider] = lambda: provider
            with TestClient(application, raise_server_exceptions=False) as test_client:
                response = test_client.get("/api/v1/model/status")
            return response.json(), recorded

    body, recorded = asyncio.run(run())

    assert len(recorded) == 1
    assert str(recorded[0].url) == "https://temporary-tunnel.example.test/health"
    assert body == {
        "available": False,
        "provider": "qwen",
        "model": "Qwen/Qwen3.5-2B",
        "synthetic": False,
        "reason": "The model endpoint health check returned HTTP 503.",
    }


_INCIDENT_PAYLOAD = {
    "title": "Checkout API latency spike",
    "description": "p99 latency rose after the latest deployment and requests are timing out.",
    "category": "Performance / Latency",
    "severity": "HIGH",
    "service": "checkout-api",
    "environment": "production",
    "raw_logs": "2026-12-17T09:00:00Z ERROR message processing failed",
}


def _post_incident_with_qwen(
    handler: Handler,
) -> tuple[dict[str, Any], list[httpx2.Request]]:
    async def run() -> tuple[dict[str, Any], list[httpx2.Request]]:
        recorded: list[httpx2.Request] = []

        async def recording_handler(request: httpx2.Request) -> httpx2.Response:
            recorded.append(request)
            return await handler(request)

        async with httpx2.AsyncClient(transport=httpx2.MockTransport(recording_handler)) as client:
            provider = QwenModelProvider(_settings(), client=client)
            repository = InMemoryIncidentRepository()
            application = create_app(_settings(model_provider="unavailable"))
            application.dependency_overrides[get_model_provider] = lambda: provider
            application.dependency_overrides[get_incident_repository] = lambda: repository
            with TestClient(application, raise_server_exceptions=False) as test_client:
                response = test_client.post("/api/v1/incidents", json=_INCIDENT_PAYLOAD)
            return response.json(), recorded

    return asyncio.run(run())


def test_qwen_incident_triage_flow_marks_health_failure_unavailable_without_predict() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/health"
        return httpx2.Response(503, text="do-not-leak-upstream-body")

    body, recorded = _post_incident_with_qwen(handler)

    assert [request.url.path for request in recorded] == ["/health"]
    assert body["triage"] == {
        "status": "unavailable",
        "provider": "qwen",
        "model": "Qwen/Qwen3.5-2B",
        "synthetic": False,
        "reason": "The model endpoint health check returned HTTP 503.",
        "result": None,
    }


def test_qwen_incident_triage_flow_completes_with_validated_predict_output() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/health":
            return httpx2.Response(200, json={"status": "ok"})
        assert request.url.path == "/predict"
        return httpx2.Response(200, json=_predict_body())

    body, recorded = _post_incident_with_qwen(handler)

    assert [request.url.path for request in recorded] == ["/health", "/predict"]
    triage = body["triage"]
    assert triage["status"] == "completed"
    assert triage["provider"] == "qwen"
    assert triage["model"] == "Qwen/Qwen3.5-2B"
    assert triage["synthetic"] is False
    assert triage["reason"] is None
    assert set(triage["result"]) == _EXPECTED_FIELDS


def test_qwen_incident_triage_flow_rejects_invalid_output_without_mock_fallback() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/health":
            return httpx2.Response(200, json={"status": "ok"})
        return httpx2.Response(
            200,
            json=_predict_body(raw_output="prose before " + json.dumps(_valid_output_payload())),
        )

    body, recorded = _post_incident_with_qwen(handler)

    assert [request.url.path for request in recorded] == ["/health", "/predict"]
    assert body["triage"] == {
        "status": "failed",
        "provider": "qwen",
        "model": "Qwen/Qwen3.5-2B",
        "synthetic": False,
        "reason": "The model provider could not complete triage for this incident.",
        "result": None,
    }
