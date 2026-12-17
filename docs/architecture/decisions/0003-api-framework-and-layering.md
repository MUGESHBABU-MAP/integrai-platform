# ADR-0003: API stack — FastAPI application factory with layered modules and Pydantic Settings

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

The backend needs strict typing, validated configuration, testable app construction, clear
separation between HTTP, configuration, infrastructure and future business logic, and minimal
dependencies. The brief approves Python 3.13, FastAPI, Pydantic and Pydantic Settings.

## Decision

- Python 3.13 (`.python-version`, `requires-python = ">=3.13,<3.14"`), managed with uv and a locked
  dependency set; package `integrai-api` under `src/integrai_api`.
- `create_app(settings)` factory in `app.py`; modules grouped by concern: `api/` (HTTP routers and
  dependencies), `core/` (config, logging, middleware, errors, request context), `db/`
  (datastore adapters), `schemas/` (Pydantic contracts). Business services will live in a
  `services/` layer when incident logic exists.
- `Settings(BaseSettings)` with env prefix `INTEGRAI_`, strict literal/range validation, `SecretStr`
  for the MongoDB URI and comma-separated CORS origin parsing via `NoDecode` plus validators.
- Lifespan owns the MongoDB client; FastAPI dependencies expose it to routes. Tests override
  dependencies rather than patching globals.
- Central exception handlers produce one error envelope; response models use `extra="forbid"`.
- Uvicorn runs through `python -m integrai_api` so structured logging settings apply consistently.
- Ruff (format + lint, broad rule set including bugbear, pyupgrade, simplify, pathlib, bandit,
  async and ruff-specific rules) and Mypy strict (with the Pydantic plugin) run on source and tests.
- Dev test client dependency is `httpx2` because Starlette 1.10 requires it for `TestClient`.

## Consequences

- Clear boundaries and easy unit testing without network access.
- Strong static guarantees across source and tests; some test ergonomics require explicit typing
  (e.g. env-based parametrised settings tests).
- Health endpoints are the only routes until security controls exist; adding business routes
  requires following the layering and the gating rules in ADR-0007.

## Alternatives considered

- **Module-level global app with settings at import time:** harder to test and configure; rejected.
- **Django or Flask:** not aligned with the approved stack and async-first API typing.
- **Adding an ODM (Beanie/Motor):** Motor is deprecated and no data model exists yet; PyMongo’s
  async client is sufficient and minimal.
- **Logging frameworks (structlog/loguru):** stdlib logging with a small JSON formatter meets the
  need with fewer dependencies.
