"""Structured JSON logging built on the Python standard library."""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from integrai_api.core.config import Settings
from integrai_api.core.request_context import get_current_request_id

SERVICE_NAME = "integrai-api"

_RESERVED_RECORD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({})).keys()) | frozenset(
    {"message", "asctime"}
)


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def __init__(self, *, service: str, environment: str) -> None:
        super().__init__()
        self._service = service
        self._environment = environment

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self._service,
            "environment": self._environment,
        }

        request_id: object = getattr(record, "request_id", None) or get_current_request_id()
        if isinstance(request_id, str) and request_id:
            payload["request_id"] = request_id

        for key, value in record.__dict__.items():
            if key in _RESERVED_RECORD_ATTRIBUTES or key.startswith("_") or key in payload:
                continue
            payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack_info"] = self.formatStack(record.stack_info)

        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(settings: Settings) -> None:
    """Configure process-wide JSON logging.

    Access logs are emitted by the request context middleware, so uvicorn's own access
    logger is disabled to avoid duplicate unstructured entries.
    """

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service=SERVICE_NAME, environment=settings.environment))

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(settings.log_level)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True

    logging.getLogger("uvicorn.access").disabled = True

    # Client libraries can log full URLs, including query strings. Keep them quiet by default.
    for logger_name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(logger_name).setLevel(logging.WARNING)


logger = logging.getLogger("integrai.api")
access_logger = logging.getLogger("integrai.access")
