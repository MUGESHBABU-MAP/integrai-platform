import asyncio

import pytest
from pydantic import SecretStr

from integrai_api.core.config import Settings
from integrai_api.providers.factory import create_model_provider
from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import (
    ModelUnavailableError,
    TriageRequest,
    UnavailableModelProvider,
)


def test_unavailable_provider_reports_honest_status() -> None:
    provider = UnavailableModelProvider()

    info = provider.info

    assert info.available is False
    assert info.provider == "unavailable"
    assert info.model is None
    assert info.synthetic is False
    assert info.reason is not None
    assert "No trained model" in info.reason


def test_unavailable_provider_never_fabricates_triage() -> None:
    provider = UnavailableModelProvider()
    request = TriageRequest(
        title="Checkout API latency spike",
        description="p99 latency rose after the latest deployment and requests are timing out.",
        category="Performance / Latency",
        severity="HIGH",
        service="checkout-api",
        environment="production",
        raw_logs="2026-12-17T09:00:00Z ERROR message processing failed",
    )

    with pytest.raises(ModelUnavailableError, match="No trained model"):
        asyncio.run(provider.triage(request))


def test_provider_factory_selects_unavailable_by_default() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
    )

    provider = create_model_provider(settings)

    assert isinstance(provider, UnavailableModelProvider)
    assert provider.info.synthetic is False


def test_provider_factory_selects_mock_only_when_explicitly_configured() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        model_provider="mock",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
    )

    provider = create_model_provider(settings)

    assert isinstance(provider, MockModelProvider)
    assert provider.info.synthetic is True


def test_provider_factory_rejects_mock_in_production_even_if_settings_bypass_validation() -> None:
    settings = Settings.model_construct(environment="production", model_provider="mock")

    with pytest.raises(ValueError, match="not allowed in production"):
        create_model_provider(settings)
