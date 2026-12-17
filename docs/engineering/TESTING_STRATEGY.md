# Testing Strategy — IntegrAI

- **Status:** describes the automated tests and quality gates implemented in Phase 1.
- **Last updated:** 2026-12-17.

## 1. Goals

- Protect the foundation contracts: validated settings, safe error envelope, request correlation,
  log privacy, health semantics, and the frontend’s readiness handling and honest status states.
- Keep the default test suites fast, deterministic and network-free.
- Prove real dependency connectivity (MongoDB) in a gated integration test and in Compose/CI, not
  by mocking everything.
- Never spend Adaption Labs credits or call external LLMs/paid services in tests.

## 2. Test layers

| Layer | Tooling | Location | Network |
| ----- | ------- | -------- | ------- |
| Backend unit | Pytest | `apps/api/tests/unit/` | None |
| Backend HTTP/integration (stubbed dependency) | Pytest + Starlette `TestClient` | `apps/api/tests/integration/test_health.py` | None |
| Backend live MongoDB | Pytest + `AsyncMongoClient` | `apps/api/tests/integration/test_mongo.py` | Compose/CI MongoDB, gated by `INTEGRAI_TEST_MONGODB_URI` |
| Frontend unit | Vitest (jsdom) | `apps/web/tests/env.test.ts`, `health.test.ts` | None (fetch stubbed) |
| Frontend component/integration | Vitest + React Testing Library | `apps/web/tests/platform-status.test.tsx`, `page.test.tsx` | None (fetch stubbed) |
| Build/type/static gates | `tsc --noEmit`, ESLint, Prettier, Ruff, Mypy, `next build` | both apps | None |
| Compose validation | `docker compose config --quiet` | root | None |
| End-to-end browser / load / security scans | — | not implemented in Phase 1 | — |

## 3. Backend tests

**Fixtures (`tests/conftest.py`)**

- `_isolate_process_state` (autouse): removes ambient `INTEGRAI_*` env vars except
  `INTEGRAI_TEST_*`, and saves/restores root logger handlers/level and `uvicorn.access` disabled
  state so logging configuration does not leak between tests.
- `test_settings`: `Settings(_env_file=None, environment="test", mongodb_uri=SecretStr(...),
  cors_origins=["http://testserver"])`.
- `app`: `create_app(test_settings)`; `client`: `TestClient(app, raise_server_exceptions=False)` in
  a context manager so lifespan runs. No real MongoDB connection is opened because ping is lazy and
  readiness tests override `get_mongo_manager` with a stub.

**Coverage map**

| Suite | What it proves |
| ----- | -------------- |
| `unit/test_config.py` | Prefixed env loading, comma-separated CORS parsing/normalisation, required MongoDB URI, scheme/host validation (`mongodb://`, `mongodb+srv://`, rejecting HTTP/PostgreSQL/empty), secret masking in repr, invalid origins rejected, invalid port/log level/database/timeout rejected |
| `unit/test_logging.py` | JSON fields and timestamp format, request ID inheritance from context, exception formatting |
| `unit/test_middleware.py` | Unique request IDs per response; access log is one JSON record with request ID/method/path/status/duration, and query-string tokens or Authorization headers never appear |
| `unit/test_errors.py` | `AppError` envelope with details; 404 and 405 envelopes and `Allow` header; framework HTTP detail not exposed; 422 validation details contain location/type but not raw input; unexpected exception returns generic 500 without internal message and logs server-side |
| `integration/test_health.py` | Liveness contract; readiness 200 with stub reachable; readiness 503 when stub raises `PyMongoError`; CORS allows configured origin and exposes `X-Request-ID`; unconfigured origin receives no allow-origin header |
| `integration/test_mongo.py` | Real `MongoManager` connects, authenticates and pings a live MongoDB, then closes; asserts database handle name; skipped when `INTEGRAI_TEST_MONGODB_URI` is unset |

The live test reads `INTEGRAI_TEST_MONGODB_URI` and `INTEGRAI_TEST_MONGODB_DATABASE`; the autouse
fixture deliberately preserves variables with the `INTEGRAI_TEST_` prefix.

## 4. Frontend tests

Vitest configuration: `jsdom`, `setupFiles: tests/setup.ts`, alias `@` → `src`. Setup imports
`@testing-library/jest-dom/vitest` and after each test runs RTL `cleanup`, `vi.unstubAllGlobals()`,
`vi.unstubAllEnvs()` and `vi.restoreAllMocks()`. `tests/test-helpers.ts` builds JSON `Response`
objects with optional status and `x-request-id`.

| Suite | What it proves |
| ----- | -------------- |
| `env.test.ts` | Default URL, whitespace/trailing-slash normalisation, rejection of relative URLs, non-http schemes, credentials, query strings and fragments |
| `health.test.ts` | Valid readiness parsing, rejection of malformed payloads, ready result with request ID, degraded 503 parsing, network failure, malformed/non-JSON response, AbortError propagation |
| `platform-status.test.tsx` | Loading state (with model always “Pending”); operational state shows API Connected/MongoDB Ready/request ID prefix and still no AI claim; degraded state; unexpected response state; invalid configuration without network call; failure then retry recovers (fetch called twice) |
| `page.test.tsx` | Hero heading, explicit pending-AI notice, pending badges, built/not-enabled columns, footer disclaimer, skip link, and live status integration |

Tests assert user-visible roles, text and request calls; they do not snapshot CSS. Visual review is
manual in a browser.

## 5. How to run

```bash
# From repository root (project-local caches configured by Makefile)
make check-api      # ruff format --check, ruff check, mypy src tests, pytest
make check-web      # prettier --check, eslint, tsc --noEmit, vitest, next build
make test-mongo     # live MongoDB test; requires INTEGRAI_TEST_MONGODB_URI
make check          # check-api + check-web + docker compose config --quiet

# Direct commands
cd apps/api && uv run pytest
cd apps/api && uv run pytest -m "not integration"        # unit + stubbed HTTP tests only
cd apps/api && INTEGRAI_TEST_MONGODB_URI='mongodb://integrai_app:<password>@localhost:27017/integrai?authSource=integrai' INTEGRAI_TEST_MONGODB_DATABASE=integrai uv run pytest
cd apps/web && npm test
cd apps/web && npm run test:watch
```

If Compose maps MongoDB to a non-default host port, adjust the URI port accordingly.

## 6. CI (`.github/workflows/ci.yml`)

- **backend:** MongoDB 8.0 service container with health check; uv 0.9.15 + Python 3.13;
  `uv sync --frozen`, Ruff format check, Ruff lint, Mypy, Pytest with `INTEGRAI_TEST_MONGODB_URI`
  pointing at the ephemeral CI MongoDB (so the live integration test runs, not skips).
- **frontend:** Node 20.19.0; `npm ci`, Prettier check, ESLint, `tsc --noEmit`, Vitest, `next build`.
- **compose:** `docker compose config --quiet`.

No real secrets are used in CI; the MongoDB credentials in the workflow are ephemeral placeholders
for the service container. No credits or external AI services are involved. The workflow is
committed and locally syntax-checked; it has not yet run on GitHub (no remote configured).

## 7. Test data and isolation rules

- Never use real customer/incident data or real credentials in tests. Placeholder URIs/passwords are
  clearly non-production.
- Unit/component tests must not depend on ambient env vars, wall-clock timing, network or execution
  order.
- Backend tests that need a live dependency are marked `integration` and skipped unless their
  environment variable is set; CI sets it.
- Do not weaken assertions or skip tests to make a build pass; fix the cause or document the gate.

## 8. Current results and gaps

Latest local execution results are reported with the Phase 1 delivery (see root README and the final
engineering report). At the time of writing: Ruff format/lint, Mypy (strict), and 33 backend tests
(32 unit/HTTP + 1 live MongoDB against the Compose stack) passed; Prettier, ESLint, TypeScript,
26 frontend tests across 4 files, and the Next.js production build passed; Compose config validated
and all three containers were healthy.

Gaps and planned improvements:

- No end-to-end browser tests (Playwright/Cypress), no accessibility automation (e.g. axe) and no
  visual regression tests. Web/API integration was verified with HTTP smoke checks and component
  tests that stub fetch.
- No coverage measurement or thresholds; coverage tooling is a candidate for the next phase once
  business logic exists.
- No contract/schema-generation tests between frontend parsers and backend Pydantic models; the
  shapes are small and covered independently. Revisit when incident endpoints arrive.
- No performance, soak, fuzz or security scanning tests.
- No model evaluation tests yet; the harness will be built with recorded fixtures so CI never calls
  a live model or spends credits (see [EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md)).
- Once tenant endpoints exist, mandatory isolation tests must prove cross-tenant reads/writes fail.
