"""ASGI middleware for request correlation and structured access logging."""

import time
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from integrai_api.core.logging import access_logger
from integrai_api.core.request_context import reset_request_id, set_request_id


class RequestContextMiddleware:
    """Assign a request ID, expose it as a response header and emit one access log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        request_id = str(uuid4())
        request.state.request_id = request_id
        request.state.started_at = time.perf_counter()
        token = set_request_id(request_id)

        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            # Unhandled exceptions are logged by the central exception handler. The access
            # log is skipped here to avoid duplicate entries for the same failure.
            raise
        else:
            duration_ms = round((time.perf_counter() - request.state.started_at) * 1000, 2)
            access_logger.info(
                "request completed",
                extra={
                    "event": "request_completed",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
        finally:
            reset_request_id(token)
