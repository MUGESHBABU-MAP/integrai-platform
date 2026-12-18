"""Model-provider boundary with an explicit, non-fabricating unavailable default."""

from dataclasses import dataclass
from typing import Protocol

from integrai_api.schemas.incident import IncidentCreate, TriageResult


class ModelProviderError(Exception):
    """Base error raised by a model provider."""


class ModelUnavailableError(ModelProviderError):
    """Raised when a provider is not configured or cannot currently be reached."""


class ModelResponseError(ModelProviderError):
    """Raised when a provider response violates metadata or output contracts."""


@dataclass(frozen=True)
class ModelProviderInfo:
    """Provider identity and availability reported to services and the API."""

    provider: str
    model: str | None
    available: bool
    reason: str | None
    synthetic: bool = False


@dataclass(frozen=True)
class TriageRequest:
    """Typed incident context passed across the model boundary."""

    title: str
    description: str
    category: str
    severity: str
    service: str | None
    environment: str | None
    raw_logs: str | None = None

    @classmethod
    def from_incident(cls, incident: IncidentCreate) -> "TriageRequest":
        """Build a provider request from a validated incident submission."""

        return cls(
            title=incident.title,
            description=incident.description,
            category=incident.category,
            severity=str(incident.severity),
            service=incident.service,
            environment=incident.environment,
            raw_logs=incident.raw_logs,
        )


class ModelProvider(Protocol):
    """Contract implemented by verified model adapters and explicit local providers."""

    @property
    def info(self) -> ModelProviderInfo:
        """Return provider identity and configured metadata."""

        ...

    async def status(self) -> ModelProviderInfo:
        """Return current availability, probing the endpoint when applicable."""

        ...

    async def triage(self, request: TriageRequest) -> TriageResult:
        """Return structured triage or raise a provider error."""

        ...

    async def aclose(self) -> None:
        """Release provider-owned resources during application shutdown."""

        ...


class UnavailableModelProvider:
    """Default provider used while no trained model or verified endpoint exists.

    It never produces, caches or simulates an analysis. If a future provider is
    configured, it must implement :class:`ModelProvider` and be wired explicitly.
    """

    _INFO = ModelProviderInfo(
        provider="unavailable",
        model=None,
        available=False,
        reason="No trained model or verified inference endpoint is configured.",
        synthetic=False,
    )

    @property
    def info(self) -> ModelProviderInfo:
        return self._INFO

    async def status(self) -> ModelProviderInfo:
        return self._INFO

    async def triage(self, request: TriageRequest) -> TriageResult:
        del request
        raise ModelUnavailableError(self._INFO.reason or "Model provider is unavailable.")

    async def aclose(self) -> None:
        return None
