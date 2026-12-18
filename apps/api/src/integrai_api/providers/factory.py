"""Explicit model-provider selection from validated settings."""

import httpx2

from integrai_api.core.config import Settings
from integrai_api.providers.mock import MockModelProvider
from integrai_api.providers.model import ModelProvider, UnavailableModelProvider
from integrai_api.providers.qwen import QwenModelProvider


def create_model_provider(
    settings: Settings,
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> ModelProvider:
    """Return exactly the configured provider; never fall back to another provider."""

    if settings.model_provider == "qwen":
        return QwenModelProvider(settings, client=http_client)
    if settings.model_provider == "mock":
        if settings.environment == "production":
            raise ValueError("Mock model provider is not allowed in production.")
        return MockModelProvider()
    return UnavailableModelProvider()
