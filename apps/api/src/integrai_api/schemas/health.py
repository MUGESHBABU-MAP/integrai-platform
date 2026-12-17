"""Response contracts for operational health endpoints."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class LiveResponse(BaseModel):
    """Liveness probe response."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    service: str
    version: str


class ReadinessChecks(BaseModel):
    """Individual dependency checks reported by the readiness probe."""

    model_config = ConfigDict(extra="forbid")

    mongodb: Literal["ok", "unavailable"]


class ReadinessResponse(BaseModel):
    """Readiness probe response."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks
