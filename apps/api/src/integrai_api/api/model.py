"""Model-provider capability status endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from integrai_api.api.dependencies import get_model_provider
from integrai_api.providers.model import ModelProvider
from integrai_api.schemas.model import ModelStatusResponse

router = APIRouter(prefix="/api/v1/model", tags=["model"])


@router.get(
    "/status",
    response_model=ModelStatusResponse,
    summary="Report model-provider availability",
)
async def model_status(
    provider: Annotated[ModelProvider, Depends(get_model_provider)],
) -> ModelStatusResponse:
    """Report the configured provider and its current live availability."""

    info = await provider.status()
    return ModelStatusResponse(
        available=info.available,
        provider=info.provider,
        model=info.model,
        synthetic=info.synthetic,
        reason=info.reason,
    )
