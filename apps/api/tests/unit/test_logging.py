import json
import logging
import sys
from datetime import datetime
from types import TracebackType

from integrai_api.core.logging import JsonFormatter
from integrai_api.core.request_context import reset_request_id, set_request_id

ExcInfo = tuple[type[BaseException], BaseException, TracebackType] | tuple[None, None, None] | None


def _build_record(
    *,
    message: str = "test event",
    level: int = logging.INFO,
    exc_info: ExcInfo = None,
) -> logging.LogRecord:
    return logging.LogRecord(
        name="integrai.api",
        level=level,
        pathname=__file__,
        lineno=42,
        msg=message,
        args=(),
        exc_info=exc_info,
    )


def test_formatter_emits_consistent_json_fields() -> None:
    formatter = JsonFormatter(service="integrai-api", environment="test")
    record = _build_record()
    record.request_id = "request-123"
    record.status_code = 200
    record.duration_ms = 12.5

    payload = json.loads(formatter.format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "integrai.api"
    assert payload["message"] == "test event"
    assert payload["service"] == "integrai-api"
    assert payload["environment"] == "test"
    assert payload["request_id"] == "request-123"
    assert payload["status_code"] == 200
    assert payload["duration_ms"] == 12.5
    assert payload["timestamp"].endswith("Z")
    datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))


def test_formatter_inherits_request_id_from_context() -> None:
    formatter = JsonFormatter(service="integrai-api", environment="test")
    record = _build_record()
    token = set_request_id("context-request-id")
    try:
        payload = json.loads(formatter.format(record))
    finally:
        reset_request_id(token)

    assert payload["request_id"] == "context-request-id"


def test_formatter_includes_formatted_exception() -> None:
    formatter = JsonFormatter(service="integrai-api", environment="test")
    try:
        raise ValueError("example failure")
    except ValueError:
        exc_info = sys.exc_info()

    record = _build_record(level=logging.ERROR, exc_info=exc_info)
    payload = json.loads(formatter.format(record))

    assert payload["level"] == "ERROR"
    assert "ValueError: example failure" in payload["exception"]
