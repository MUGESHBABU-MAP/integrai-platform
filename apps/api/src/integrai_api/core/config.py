"""Environment-based application configuration validated with Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import AnyHttpUrl, Field, SecretStr, TypeAdapter, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_HTTP_URL_ADAPTER: TypeAdapter[AnyHttpUrl] = TypeAdapter(AnyHttpUrl)


class Settings(BaseSettings):
    """Runtime settings loaded from ``INTEGRAI_*`` environment variables or ``.env``."""

    model_config = SettingsConfigDict(
        env_prefix="INTEGRAI_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="IntegrAI API", min_length=1, max_length=100)
    environment: Literal["local", "test", "production"] = "local"
    # Explicit opt-in provider selection. The deterministic synthetic mock provider is
    # local/test only and is rejected in production (ADR-0010). The temporary Kaggle Qwen
    # provider is also opt-in and never a fallback for another provider (ADR-0011).
    model_provider: Literal["unavailable", "mock", "qwen"] = "unavailable"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    port: int = Field(default=8000, ge=1, le=65535)

    # Kept secret so the URI (which may contain credentials) is not exposed in reprs or logs.
    mongodb_uri: SecretStr
    mongodb_database: str = Field(default="integrai", pattern=r"^[A-Za-z0-9_-]{1,63}$")
    mongodb_connect_timeout_ms: int = Field(default=3000, ge=250, le=60000)
    mongodb_server_selection_timeout_ms: int = Field(default=3000, ge=250, le=60000)

    # Temporary Kaggle-hosted fine-tuned Qwen adapter (ADR-0011). These values are only
    # required when model_provider == "qwen"; credentials stay secret and are never logged.
    qwen_base_url: AnyHttpUrl | None = None
    qwen_api_key: SecretStr | None = None
    qwen_timeout_seconds: float = Field(default=60.0, ge=1.0, le=300.0)
    qwen_health_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    qwen_expected_model: str = Field(default="Qwen/Qwen3.5-2B", min_length=1, max_length=200)
    qwen_expected_model_revision: str = Field(
        default="15852e8c16360a2fea060d615a32b45270f8a8fc",
        min_length=1,
        max_length=200,
    )
    qwen_expected_adapter: str | None = Field(default=None, max_length=300)

    # Temporary server-owned workspace identity for the pre-auth local build.
    # This is not authentication and must never be accepted from a request body.
    local_tenant_id: str = Field(default="local-dev", pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    @model_validator(mode="after")
    def validate_provider_configuration(self) -> Self:
        if self.environment == "production" and self.model_provider == "mock":
            raise ValueError("INTEGRAI_MODEL_PROVIDER=mock is not allowed in production")
        if self.model_provider == "qwen":
            missing: list[str] = []
            if self.qwen_base_url is None:
                missing.append("INTEGRAI_QWEN_BASE_URL")
            if self.qwen_api_key is None or not self.qwen_api_key.get_secret_value().strip():
                missing.append("INTEGRAI_QWEN_API_KEY")
            if self.qwen_expected_adapter is None:
                missing.append("INTEGRAI_QWEN_EXPECTED_ADAPTER")
            if missing:
                raise ValueError("INTEGRAI_MODEL_PROVIDER=qwen requires: " + ", ".join(missing))
        return self

    @field_validator("log_level", mode="before")
    @classmethod
    def normalise_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator(
        "qwen_base_url",
        "qwen_api_key",
        "qwen_expected_adapter",
        mode="before",
    )
    @classmethod
    def empty_optional_qwen_value_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("qwen_base_url")
    @classmethod
    def validate_qwen_base_url(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is None:
            return None
        if value.username or value.password or value.query or value.fragment:
            raise ValueError(
                "INTEGRAI_QWEN_BASE_URL must not include credentials, query strings or fragments"
            )
        return value

    @field_validator("mongodb_uri")
    @classmethod
    def validate_mongodb_uri(cls, value: SecretStr) -> SecretStr:
        raw_value = value.get_secret_value().strip()
        scheme, separator, remainder = raw_value.partition("://")
        if (
            scheme not in {"mongodb", "mongodb+srv"}
            or not separator
            or not remainder
            or remainder.startswith(("/", "?", "#"))
            or any(character.isspace() for character in raw_value)
        ):
            raise ValueError("must be a valid mongodb:// or mongodb+srv:// connection URI")
        return SecretStr(raw_value)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("must contain at least one origin")

        normalised: list[str] = []
        for origin in value:
            try:
                parsed = _HTTP_URL_ADAPTER.validate_python(origin)
            except ValueError as exc:
                raise ValueError("must contain valid http(s) origins") from exc

            if (
                parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError(
                    "origins must not include paths, credentials, queries or fragments"
                )

            normalised.append(str(parsed).rstrip("/"))

        return normalised


@lru_cache
def get_settings() -> Settings:
    """Return cached settings for the process."""

    return Settings()
