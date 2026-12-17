"""Operational health endpoints used by local tooling and container orchestrators."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from starlette import status

from integrai_api import __version__
from integrai_api.api.dependencies import get_mongo_manager
from integrai_api.core.logging import SERVICE_NAME, logger
from integrai_api.db.mongo import MongoManager
from integrai_api.schemas.health import LiveResponse, ReadinessChecks, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health/live",
    response_model=LiveResponse,
    summary="Liveness probe",
)
async def liveness() -> LiveResponse:
    """Report that the API process is running and able to serve requests."""

    return LiveResponse(service=SERVICE_NAME, version=__version__)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more required dependencies are unavailable.",
        }
    },
)
async def readiness(
    mongo: Annotated[MongoManager, Depends(get_mongo_manager)],
) -> JSONResponse:
    """Report whether the API can serve traffic that depends on MongoDB."""

    try:
        await mongo.ping()
    except (PyMongoError, TimeoutError):
        logger.warning(
            "readiness check failed",
            extra={"event": "readiness_failed", "dependency": "mongodb"},
        )
        payload = ReadinessResponse(
            status="not_ready",
            checks=ReadinessChecks(mongodb="unavailable"),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    payload = ReadinessResponse(status="ready", checks=ReadinessChecks(mongodb="ok"))
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content=payload.model_dump(mode="json"),
    )
