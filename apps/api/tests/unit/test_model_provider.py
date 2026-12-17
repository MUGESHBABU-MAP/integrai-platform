import asyncio

import pytest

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
    )

    with pytest.raises(ModelUnavailableError, match="No trained model"):
        asyncio.run(provider.triage(request))
