"""Response contracts for the model-provider boundary."""

from pydantic import BaseModel, ConfigDict, Field


class ModelStatusResponse(BaseModel):
    """Honest availability status for model-backed capabilities."""

    model_config = ConfigDict(extra="forbid")

    available: bool
    provider: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=200)
    synthetic: bool = False
    reason: str | None = Field(default=None, max_length=500)
