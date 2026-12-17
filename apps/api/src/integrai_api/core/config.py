"""Environment-based application configuration validated with Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AnyHttpUrl, Field, SecretStr, TypeAdapter, field_validator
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
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    port: int = Field(default=8000, ge=1, le=65535)

    # Kept secret so the URI (which may contain credentials) is not exposed in reprs or logs.
    mongodb_uri: SecretStr
    mongodb_database: str = Field(default="integrai", pattern=r"^[A-Za-z0-9_-]{1,63}$")
    mongodb_connect_timeout_ms: int = Field(default=3000, ge=250, le=60000)
    mongodb_server_selection_timeout_ms: int = Field(default=3000, ge=250, le=60000)

    # Temporary server-owned workspace identity for the pre-auth local build.
    # This is not authentication and must never be accepted from a request body.
    local_tenant_id: str = Field(default="local-dev", pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def normalise_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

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
