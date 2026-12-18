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


def test_model_provider_defaults_to_unavailable() -> None:
    settings = Settings(
        _env_file=None,
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
    )

    assert settings.model_provider == "unavailable"


@pytest.mark.parametrize("environment", ["local", "test"])
def test_mock_model_provider_is_allowed_outside_production(environment: str) -> None:
    settings = Settings(
        _env_file=None,
        environment=environment,
        model_provider="mock",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
    )

    assert settings.model_provider == "mock"


def test_model_provider_loads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTEGRAI_MONGODB_URI", "mongodb://localhost:27017/integrai")
    monkeypatch.setenv("INTEGRAI_MODEL_PROVIDER", "mock")

    settings = Settings(_env_file=None, environment="local")

    assert settings.model_provider == "mock"


def test_mock_model_provider_is_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="not allowed in production"):
        Settings(
            _env_file=None,
            environment="production",
            model_provider="mock",
            mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
        )


def test_production_allows_unavailable_model_provider() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
    )

    assert settings.model_provider == "unavailable"


def test_invalid_model_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTEGRAI_MONGODB_URI", "mongodb://localhost:27017/integrai")
    monkeypatch.setenv("INTEGRAI_MODEL_PROVIDER", "unknown")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="local")


def _qwen_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "test",
        "model_provider": "qwen",
        "qwen_base_url": "https://temporary-tunnel.example.test/",
        "qwen_api_key": SecretStr("not-a-real-bearer-token"),
        "qwen_expected_adapter": "adapter-metadata-id",
        "mongodb_uri": SecretStr("mongodb://localhost:27017/integrai"),
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_qwen_provider_loads_explicit_configuration_and_defaults() -> None:
    settings = _qwen_settings()

    assert settings.model_provider == "qwen"
    assert str(settings.qwen_base_url).rstrip("/") == "https://temporary-tunnel.example.test"
    assert settings.qwen_expected_model == "Qwen/Qwen3.5-2B"
    assert settings.qwen_expected_model_revision == "15852e8c16360a2fea060d615a32b45270f8a8fc"
    assert settings.qwen_expected_adapter == "adapter-metadata-id"
    assert settings.qwen_timeout_seconds == 60.0
    assert settings.qwen_health_timeout_seconds == 5.0


def test_qwen_configuration_loads_from_prefixed_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INTEGRAI_ENVIRONMENT", "test")
    monkeypatch.setenv("INTEGRAI_MODEL_PROVIDER", "qwen")
    monkeypatch.setenv("INTEGRAI_QWEN_BASE_URL", "https://env-tunnel.example.test/")
    monkeypatch.setenv("INTEGRAI_QWEN_API_KEY", "env-secret-qwen-token")
    monkeypatch.setenv("INTEGRAI_QWEN_EXPECTED_ADAPTER", "env-adapter-id")
    monkeypatch.setenv("INTEGRAI_QWEN_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("INTEGRAI_QWEN_HEALTH_TIMEOUT_SECONDS", "3")
    monkeypatch.setenv("INTEGRAI_MONGODB_URI", "mongodb://localhost:27017/integrai")

    settings = Settings(_env_file=None)

    assert settings.model_provider == "qwen"
    assert str(settings.qwen_base_url).rstrip("/") == "https://env-tunnel.example.test"
    assert settings.qwen_api_key is not None
    assert settings.qwen_api_key.get_secret_value() == "env-secret-qwen-token"
    assert settings.qwen_expected_adapter == "env-adapter-id"
    assert settings.qwen_timeout_seconds == 45.0
    assert settings.qwen_health_timeout_seconds == 3.0
    assert "env-secret-qwen-token" not in repr(settings)


def test_qwen_configuration_masks_api_key_in_representation() -> None:
    settings = _qwen_settings(qwen_api_key=SecretStr("very-secret-qwen-token"))

    assert "very-secret-qwen-token" not in repr(settings)
    assert "very-secret-qwen-token" not in str(settings)


@pytest.mark.parametrize(
    "missing_field",
    ["qwen_base_url", "qwen_api_key", "qwen_expected_adapter"],
)
def test_qwen_provider_requires_base_url_key_and_expected_adapter(missing_field: str) -> None:
    overrides: dict[str, object] = {missing_field: None}

    with pytest.raises(ValidationError, match="INTEGRAI_MODEL_PROVIDER=qwen requires"):
        _qwen_settings(**overrides)


def test_qwen_provider_requires_non_blank_api_key() -> None:
    with pytest.raises(ValidationError, match="INTEGRAI_QWEN_API_KEY"):
        _qwen_settings(qwen_api_key=SecretStr("   "))


@pytest.mark.parametrize(
    "value",
    [None, "", "   "],
)
def test_optional_qwen_values_accept_empty_configuration(value: object) -> None:
    if value is not None and not isinstance(value, str):
        raise AssertionError("unreachable")
    settings = Settings(
        _env_file=None,
        mongodb_uri=SecretStr("mongodb://localhost:27017/integrai"),
        qwen_base_url=value,
        qwen_api_key=value,
        qwen_expected_adapter=value,
    )

    assert settings.qwen_base_url is None
    assert settings.qwen_api_key is None
    assert settings.qwen_expected_adapter is None


@pytest.mark.parametrize(
    "base_url",
    [
        "http://user:password@tunnel.example.test",
        "https://tunnel.example.test/?token=leak",
        "https://tunnel.example.test/#fragment",
        "not-a-url",
    ],
)
def test_qwen_base_url_rejects_credentials_query_fragment_and_non_urls(base_url: str) -> None:
    with pytest.raises(ValidationError):
        _qwen_settings(qwen_base_url=base_url)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("qwen_timeout_seconds", 0.5),
        ("qwen_timeout_seconds", 301.0),
        ("qwen_health_timeout_seconds", 0.1),
        ("qwen_health_timeout_seconds", 31.0),
    ],
)
def test_qwen_timeouts_are_bounded(field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        _qwen_settings(**{field: value})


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
