# ADR-0005: Structured JSON logging, request correlation and a central error envelope

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

The platform will eventually handle sensitive incident evidence. Operability requires correlated,
machine-readable logs, and API consumers need predictable errors that never leak internals. Phase 1
needs these foundations before sensitive data or business endpoints exist.

## Decision

- Implement a standard-library `JsonFormatter` and logging setup in `core/logging.py`; emit logs to
  stdout as single-line JSON with consistent fields (`timestamp`, `level`, `logger`, `message`,
  `service`, `environment`, optional `request_id`, event-specific fields, exception text).
- Pure ASGI `RequestContextMiddleware` generates a UUID4 per request (never trusts an inbound ID),
  binds it to a context variable and request state, returns it as `X-Request-ID`, and emits one
  access log (`event=request_completed`) containing method, path without query string, status and
  duration. Unhandled exceptions are logged once by the exception handler with traceback.
- Disable Uvicorn’s access logger, route Uvicorn loggers through JSON, and raise `httpx`, `httpx2`
  and `httpcore` loggers to WARNING to prevent full-URL/query logging.
- Centralise errors in `core/errors.py`: `AppError`/`ErrorCode` and handlers for validation, HTTP
  exceptions and unexpected exceptions all return
  `{"error": {"code", "message", "request_id", "details"?}}` with a matching `X-Request-ID`.
  Validation details include location/message/type but never raw rejected values; unexpected errors
  return a generic 500 message while details are logged server-side.
- CORS is restricted to configured origins, `GET`, `Content-Type`, no credentials, and exposes
  `X-Request-ID`.

## Consequences

- Requests can be traced from browser display (`request_id` prefix in the status card) to API logs.
- No headers, bodies or query strings are logged; future business logging must follow the same rule
  and redact evidence content.
- Log aggregation, retention and audit logs are not implemented yet; logs only go to container
  stdout.
- One access log per completed request; when an unhandled exception occurs only the error log is
  emitted.

## Alternatives considered

- **structlog/loguru:** richer ergonomics but an extra dependency and configuration surface not
  needed for the current schema.
- **Framework default error responses:** inconsistent shapes and potential detail leakage; rejected.
- **Trusting inbound `X-Request-ID`:** enables log injection/correlation spoofing unless sanitised;
  deferred until a trusted gateway exists.

## Open questions

- Whether distributed tracing (OpenTelemetry) will replace or complement request IDs.
