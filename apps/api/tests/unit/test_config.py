import pytest
from pydantic import SecretStr, ValidationError

from integrai_api.core.config import Settings


def test_settings_load_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "INTEGRAI_MONGODB_URI",
        "mongodb://integrai_app:local-password@localhost:27017/integrai?authSource=integrai",
    )
    monkeypatch.setenv("INTEGRAI_MONGODB_DATABASE", "integrai_test")
    monkeypatch.setenv("INTEGRAI_LOG_LEVEL", "debug")
    monkeypatch.setenv(
        "INTEGRAI_CORS_ORIGINS",
        "http://localhost:3000, https://console.example.test/",
    )

    settings = Settings(_env_file=None)

    assert settings.mongodb_database == "integrai_test"
    assert settings.log_level == "DEBUG"
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://console.example.test",
    ]
    assert settings.mongodb_uri.get_secret_value().startswith("mongodb://")


def test_required_mongodb_uri_is_not_silently_defaulted() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    assert "mongodb_uri" in str(error.value)


@pytest.mark.parametrize(
    "uri",
    ["http://localhost:27017", "postgresql://localhost/integrai", "mongodb://"],
)
def test_mongodb_uri_requires_supported_scheme(uri: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mongodb_uri=SecretStr(uri))


def test_mongodb_uri_is_masked_in_settings_representation() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri=SecretStr(
            "mongodb://integrai_app:very-secret-password@localhost:27017/integrai"
        ),
    )

    assert "very-secret-password" not in repr(settings)


@pytest.mark.parametrize(
    "origins",
    [
        "",
        "not-a-url",
        "ftp://localhost:3000",
        "http://localhost:3000/path",
        "http://user:password@localhost:3000",
    ],
)
def test_cors_origins_reject_invalid_values(origins: str) -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
            cors_origins=origins,
        )


@pytest.mark.parametrize(
    ("env_name", "value"),
    [
        ("PORT", "0"),
        ("PORT", "70000"),
        ("LOG_LEVEL", "TRACE"),
        ("MONGODB_DATABASE", "invalid database name"),
        ("MONGODB_CONNECT_TIMEOUT_MS", "100"),
    ],
)
def test_invalid_settings_are_rejected(
    monkeypatch: pytest.MonkeyPatch, env_name: str, value: str
) -> None:
    monkeypatch.setenv("INTEGRAI_MONGODB_URI", "mongodb://localhost:27017/integrai")
    monkeypatch.setenv(f"INTEGRAI_{env_name}", value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
