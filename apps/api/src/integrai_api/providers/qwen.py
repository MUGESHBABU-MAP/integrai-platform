"""Temporary Kaggle-hosted Qwen adapter through the backend model boundary (ADR-0011)."""

from typing import Any

import httpx2
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from integrai_api.core.config import Settings
from integrai_api.providers.model import (
    ModelProviderError,
    ModelProviderInfo,
    ModelResponseError,
    ModelUnavailableError,
    TriageRequest,
)
from integrai_api.providers.strict_output import (
    StrictOutputError,
    parse_triage_output,
    strict_json_loads,
)
from integrai_api.schemas.incident import TriageResult

_PROVIDER_NAME = "qwen"
_INVALID_RESPONSE_REASON = "The model endpoint returned an invalid response."
_TRUNCATED_OUTPUT_REASON = "The model output was truncated."
_CONTRACT_REASON = "The model output did not satisfy the triage contract."
_METADATA_MISMATCH_REASON = "The model endpoint metadata does not match the configured model."


class QwenPredictMetadata(BaseModel):
    """Exact provenance metadata required from the temporary Kaggle endpoint."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=200)
    model_revision: str = Field(min_length=1, max_length=200)
    adapter: str = Field(min_length=1, max_length=300)
    hit_max_new_tokens: StrictBool


class QwenPredictResponse(BaseModel):
    """Exact envelope returned by ``POST /predict``."""

    model_config = ConfigDict(extra="forbid")

    raw_output: str
    metadata: QwenPredictMetadata


class QwenModelProvider:
    """Call an explicitly configured, bearer-protected Kaggle inference endpoint.

    The endpoint is temporary hosting only: it can expire, change URL or be unavailable.
    Failures never fall back to mock or unavailable providers, and invalid or truncated model
    output is never repaired or persisted.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx2.AsyncClient | None = None,
    ) -> None:
        if settings.qwen_base_url is None:
            raise ValueError("INTEGRAI_QWEN_BASE_URL is required for the qwen provider.")
        if settings.qwen_api_key is None or not settings.qwen_api_key.get_secret_value().strip():
            raise ValueError("INTEGRAI_QWEN_API_KEY is required for the qwen provider.")
        if settings.qwen_expected_adapter is None:
            raise ValueError("INTEGRAI_QWEN_EXPECTED_ADAPTER is required for the qwen provider.")

        self._base_url = str(settings.qwen_base_url).rstrip("/")
        self._api_key = settings.qwen_api_key
        self._timeout_seconds = settings.qwen_timeout_seconds
        self._health_timeout_seconds = settings.qwen_health_timeout_seconds
        self._expected_model = settings.qwen_expected_model
        self._expected_model_revision = settings.qwen_expected_model_revision
        self._expected_adapter = settings.qwen_expected_adapter
        self._client = client or httpx2.AsyncClient(
            timeout=httpx2.Timeout(settings.qwen_timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = client is None
        self._info = ModelProviderInfo(
            provider=_PROVIDER_NAME,
            model=self._expected_model,
            available=True,
            reason="Temporary Kaggle Qwen endpoint configured; live availability uses /health.",
            synthetic=False,
        )

    @property
    def info(self) -> ModelProviderInfo:
        return self._info

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}

    def _status_info(self, *, available: bool, reason: str | None) -> ModelProviderInfo:
        return ModelProviderInfo(
            provider=_PROVIDER_NAME,
            model=self._expected_model,
            available=available,
            reason=reason,
            synthetic=False,
        )

    async def status(self) -> ModelProviderInfo:
        """Probe the bearer-protected ``/health`` endpoint with a bounded timeout."""

        try:
            response = await self._client.get(
                f"{self._base_url}/health",
                headers={**self._auth_headers(), "Accept": "application/json"},
                timeout=self._health_timeout_seconds,
            )
        except httpx2.TimeoutException:
            return self._status_info(
                available=False,
                reason="The model endpoint timed out during its health check.",
            )
        except httpx2.TransportError:
            return self._status_info(available=False, reason="The model endpoint is unreachable.")
        except httpx2.HTTPError:
            return self._status_info(
                available=False,
                reason="The model endpoint health check could not be completed.",
            )

        if response.status_code in {401, 403}:
            return self._status_info(
                available=False,
                reason="The model endpoint rejected the configured credentials.",
            )
        if response.status_code != 200:
            return self._status_info(
                available=False,
                reason=f"The model endpoint health check returned HTTP {response.status_code}.",
            )

        try:
            body = strict_json_loads(response.text)
        except StrictOutputError:
            return self._status_info(
                available=False,
                reason="The model endpoint returned an invalid health response.",
            )
        if not isinstance(body, dict) or body.get("status") != "ok":
            return self._status_info(
                available=False,
                reason="The model endpoint returned an invalid health response.",
            )
        return self._status_info(available=True, reason=None)

    @staticmethod
    def _request_payload(request: TriageRequest) -> dict[str, Any]:
        return {
            "title": request.title,
            "description": request.description,
            "category": request.category,
            "severity": request.severity,
            "service": request.service,
            "environment": request.environment,
            "raw_logs": request.raw_logs,
        }

    @staticmethod
    def _validate_predict_response(response: httpx2.Response) -> QwenPredictResponse:
        try:
            body = strict_json_loads(response.text)
            return QwenPredictResponse.model_validate(body)
        except (StrictOutputError, ValidationError) as exc:
            raise ModelResponseError(_INVALID_RESPONSE_REASON) from exc

    def _validate_metadata(self, metadata: QwenPredictMetadata) -> None:
        if (
            metadata.model != self._expected_model
            or metadata.model_revision != self._expected_model_revision
            or metadata.adapter != self._expected_adapter
        ):
            raise ModelResponseError(_METADATA_MISMATCH_REASON)
        if metadata.hit_max_new_tokens:
            raise ModelResponseError(_TRUNCATED_OUTPUT_REASON)

    async def triage(self, request: TriageRequest) -> TriageResult:
        """Call ``POST /predict`` and strictly validate provenance, truncation and output."""

        try:
            response = await self._client.post(
                f"{self._base_url}/predict",
                headers={
                    **self._auth_headers(),
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                json=self._request_payload(request),
                timeout=self._timeout_seconds,
            )
        except httpx2.TimeoutException as exc:
            raise ModelUnavailableError("The model endpoint timed out.") from exc
        except httpx2.TransportError as exc:
            raise ModelUnavailableError("The model endpoint is unreachable.") from exc
        except httpx2.HTTPError as exc:
            raise ModelProviderError("The model endpoint request could not be completed.") from exc

        if response.status_code in {401, 403}:
            raise ModelUnavailableError("The model endpoint rejected the configured credentials.")
        if response.status_code == 404:
            raise ModelUnavailableError("The model endpoint could not be found.")
        if response.status_code in {408, 425, 429} or response.status_code >= 500:
            raise ModelUnavailableError("The model endpoint is currently unavailable.")
        if response.status_code != 200:
            raise ModelProviderError("The model endpoint rejected the triage request.")

        parsed_response = self._validate_predict_response(response)
        self._validate_metadata(parsed_response.metadata)
        try:
            parsed_output = parse_triage_output(parsed_response.raw_output)
        except StrictOutputError as exc:
            raise ModelResponseError(_CONTRACT_REASON) from exc
        return parsed_output.result

    async def aclose(self) -> None:
        """Close the provider-owned HTTP client."""

        if self._owns_client:
            await self._client.aclose()
