"""Request-scoped correlation context."""

from contextvars import ContextVar, Token

from fastapi import Request

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def set_request_id(request_id: str) -> Token[str | None]:
    """Bind a request ID to the current execution context."""

    return _request_id_var.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request ID binding."""

    _request_id_var.reset(token)


def get_current_request_id() -> str | None:
    """Return the request ID bound to the current execution context, if any."""

    return _request_id_var.get()


def get_request_id(request: Request | None = None) -> str | None:
    """Return the request ID from request state or the current context."""

    if request is not None:
        state_request_id: object = getattr(request.state, "request_id", None)
        if isinstance(state_request_id, str) and state_request_id:
            return state_request_id
    return get_current_request_id()
