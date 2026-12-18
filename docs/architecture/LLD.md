# Low-Level Design — IntegrAI (Phase 1)

- **Status:** describes the code and configuration actually present in this repository as of
  2026-12-18, including the incident-workspace milestone and the temporary live-verified Qwen
  inference integration. Planned extension points are marked “planned”.
- **Related:** [HLD.md](HLD.md), [ADR index](decisions/README.md),
  [TESTING_STRATEGY.md](../engineering/TESTING_STRATEGY.md),
  [ADR-0009](decisions/0009-incident-workspace-local-tenant-and-model-boundary.md),
  [ADR-0010](decisions/0010-deterministic-mock-provider-policy.md).

> **Contract update (2026-12-17):** `TriageResult` now matches the nine-field `IncidentTriage`
> schema (adding `incident_category`, `severity`, `summary`, `escalation_required` and non-empty
> list constraints). `TriageState`, `ModelProviderInfo` and `ModelStatusResponse` carry
> `synthetic: bool = False`, propagated from the provider by `IncidentService`; existing stored
> documents with `result: null` and no `synthetic` field remain valid. The opt-in local-dev
> `MockModelProvider` (`providers/mock.py`, selected by `INTEGRAI_MODEL_PROVIDER=mock`) is
> implemented under ADR-0010; it is rejected in production and never used as a fallback.
> **Temporary Kaggle update (2026-12-18):** `QwenModelProvider` (`providers/qwen.py`, selected by
> `INTEGRAI_MODEL_PROVIDER=qwen`) implements the same boundary under ADR-0011 with live `/health`
> probing, bounded async HTTP lifecycle and strict response/output validation. `ModelProvider`
> now includes `async status()` and `async aclose()`; provider status is live rather than static.
> Live end-to-end inference was verified for one incident on 2026-12-18 through a temporary
> authenticated HTTPS Pinggy tunnel (model `Qwen/Qwen3.5-2B`, adapter
> `mugeshbabu/integrai-incident-intelligence`, incident
> `25a3a919-7ee4-4c43-a12c-96415a8c9881`); mocked transport tests are still not real inference.

> **Milestone update (2026-12-17):** The incident workspace adds `providers/model.py`,
> `repositories/incidents.py`, `services/incidents.py`, `schemas/incident.py`, `schemas/model.py`,
> `api/incidents.py` and `api/model.py` in the API, and the `/incidents`, `/incidents/[id]` routes
> plus incident components, `lib/incidents.ts` and tests in the web app. Optional `raw_logs`
> (trimmed, up to 20,000 characters, blank becomes `null`) flows through `IncidentCreate`,
> `StoredIncident`, `IncidentResponse`, `TriageRequest`, the submission form and the detail view;
> `service` is labelled as the service or source system. Sections 2.1–2.3 and 4.2/5 below include
> the new settings, wiring and tests; the earlier foundation description remains accurate for the
> rest.

## 1. Repository layout

```text
apps/api/
  pyproject.toml            package metadata, deps, ruff/mypy/pytest config
  uv.lock                   locked Python dependencies (34 packages incl. dev)
  .python-version           3.13
  .env.example              INTEGRAI_* template
  Dockerfile, .dockerignore
  src/integrai_api/
    __init__.py             __version__ = "0.1.0"
    __main__.py             uvicorn runner used by the container
    main.py                 ASGI app instance for uvicorn integrai_api.main:app
    app.py                  create_app() application factory
    core/
      config.py             Settings(BaseSettings), get_settings()
      request_context.py    ContextVar request ID helpers
      logging.py            JsonFormatter, configure_logging(), loggers
      middleware.py         RequestContextMiddleware
      errors.py             ErrorCode, AppError, handlers, register_exception_handlers()
    db/mongo.py             MongoManager
    providers/model.py      ModelProvider, ModelProviderInfo, TriageRequest, UnavailableModelProvider,
                            ModelUnavailableError, ModelResponseError
    providers/mock.py       MockModelProvider (opt-in local-dev deterministic synthetic output)
    providers/qwen.py       QwenModelProvider (opt-in temporary Kaggle endpoint; strict contract)
    providers/strict_output.py  strict JSON/single-fence parser and TriageResult validation
    providers/factory.py    create_model_provider (explicit selection; no fallback)
    repositories/incidents.py  IncidentRepository, MongoIncidentRepository, IncidentStorageError
    services/incidents.py   IncidentService
    api/
      dependencies.py       get_mongo_manager/get_app_settings/get_incident_repository/get_model_provider/get_incident_service
      health.py             /health/live, /health/ready
      incidents.py          /api/v1/incidents (POST, GET, GET /{id}, POST /{id}/triage)
      model.py              /api/v1/model/status
    schemas/
      incident.py           IncidentCreate, StoredIncident, IncidentResponse, TriageState, TriageResult
      model.py              ModelStatusResponse
      health.py             LiveResponse, ReadinessChecks, ReadinessResponse
  tests/
    conftest.py             isolation, settings, app, client, fake repository fixtures
    fakes.py                InMemoryIncidentRepository, FailingIncidentRepository
    unit/                   config, logging, middleware, errors, incident schemas/service, model provider
    integration/            health + incident HTTP tests, live MongoDB repository/health tests
apps/web/
  package.json, package-lock.json, tsconfig.json, next.config.ts
  eslint.config.mjs, .prettierrc.json, .prettierignore, postcss.config.mjs
  vitest.config.ts, .env.example, Dockerfile, .dockerignore
  src/
    app/                    layout.tsx, page.tsx, globals.css, icon.svg, incidents/page.tsx, incidents/[id]/page.tsx
    components/             brand, site-header, site-footer, section-intro, capability-card, platform-status,
                            incident-labels, incident-workspace, incident-detail, triage-panel
    lib/                    env.ts, health.ts, model-status.ts, incidents.ts
  tests/                    setup/helpers/fixtures, env/health/model-status/page/platform-status/incident-library/triage/workspace/detail tests
ml/                         independent uv project: dataset audit, cleaning, validation, taxonomy, splitting, reports
docs/ml/                    dataset engineering README and report
infra/mongo/init.js         idempotent local app-user bootstrap
docker-compose.yml          mongo + api + web
Makefile                    developer commands
.github/workflows/ci.yml    CI jobs
```

## 2. Backend design

### 2.1 Configuration (`core/config.py`)

`Settings(BaseSettings)` uses `env_prefix="INTEGRAI_"`, `env_file=".env"` (relative to process CWD),
`case_sensitive=False`, `extra="ignore"`.

| Field                              | Type / literal                                   | Default                   | Notes |
| ---------------------------------- | ------------------------------------------------ | ------------------------- | ----- |
| `app_name`                         | `str`, 1–100                                     | `IntegrAI API`            | FastAPI title |
| `environment`                      | `Literal["local","test","production"]`           | `local`                   | `production` disables `/docs` and `/openapi.json` |
| `model_provider`                   | `Literal["unavailable","mock","qwen"]`           | `unavailable`             | Explicit provider selection; `mock` is rejected when `environment=production` (ADR-0010); `qwen` requires base URL, API key and expected adapter (ADR-0011); no silent fallback |
| `qwen_base_url`                    | `AnyHttpUrl \| None`                             | `None`                    | Required for `qwen`; http(s) URL with no credentials, query or fragment; temporary Kaggle tunnel URL can change |
| `qwen_api_key`                     | `SecretStr \| None`                              | `None`                    | Required for `qwen`; masked and never logged; blank optional values normalise to `None` |
| `qwen_expected_adapter`            | `str \| None`, max 300                           | `None`                    | Required for `qwen`; adapter metadata identifier expected from `/predict` |
| `qwen_expected_model` / `qwen_expected_model_revision` | `str`                         | `Qwen/Qwen3.5-2B` / `15852e8c16360a2fea060d615a32b45270f8a8fc` | Fixed base-model identity verified against `/predict` metadata |
| `qwen_timeout_seconds`             | `float`, 1–300                                    | `60.0`                    | Bounded `/predict` request timeout |
| `qwen_health_timeout_seconds`      | `float`, 0.5–30                                   | `5.0`                     | Bounded `/health` probe timeout |
| `log_level`                        | `Literal["DEBUG","INFO","WARNING","ERROR","CRITICAL"]` | `INFO`              | Before-validator uppercases strings |
| `host` / `port`                    | `str` / `int` 1–65535                            | `127.0.0.1` / `8000`      | Used by `python -m integrai_api` |
| `mongodb_uri`                      | `SecretStr`, required                            | —                         | Must start `mongodb://` or `mongodb+srv://`, have a non-empty remainder not starting with `/`, `?`, `#`, and contain no whitespace |
| `mongodb_database`                 | `str` pattern `^[A-Za-z0-9_-]{1,63}$`            | `integrai`                | Passed to PyMongo |
| `mongodb_connect_timeout_ms`       | `int` 250–60000                                  | `3000`                    | PyMongo `connectTimeoutMS` |
| `mongodb_server_selection_timeout_ms` | `int` 250–60000                               | `3000`                    | PyMongo `serverSelectionTimeoutMS` |
| `cors_origins`                     | `Annotated[list[str], NoDecode]`                 | `["http://localhost:3000"]` | String env values are split on commas; each entry validated as http(s) URL with no path/credentials/query/fragment; trailing `/` stripped; list must be non-empty |
| `local_tenant_id`                  | `str` pattern `^[a-z0-9][a-z0-9_-]{0,63}$`       | `local-dev`               | Temporary server-owned workspace identity for the pre-auth local incident workspace; never accepted from client input |

`get_settings()` is `lru_cache`d; tests construct isolated `Settings(_env_file=None, ...)` instances
and the autouse fixture removes ambient `INTEGRAI_*` env vars (keeping `INTEGRAI_TEST_*`).

### 2.2 Application factory (`app.py`)

`create_app(settings: Settings | None = None) -> FastAPI`:

1. Resolves settings (`settings or get_settings()`).
2. Calls `configure_logging(settings)`.
3. Defines `lifespan`: constructs `MongoManager` from settings, assigns `app.state.mongo` and
   `app.state.incident_repository = MongoIncidentRepository(mongo.database)`, logs `startup`; on
   shutdown closes the provider-owned HTTP client via `model_provider.aclose()` when present, then
   awaits `mongo.close()` and logs `shutdown`.
4. Creates `FastAPI` with title, version, description, `docs_url="/docs"` and
   `openapi_url="/openapi.json"` only when `environment != "production"`, `redoc_url=None`.
5. Attaches `resolved_settings` to `app.state.settings` and the explicitly selected provider from
   `create_model_provider(resolved_settings)` to `app.state.model_provider`.
6. Adds `CORSMiddleware` (`allow_origins=settings.cors_origins`, `allow_credentials=False`,
   `allow_methods=["GET", "POST"]`, `allow_headers=["Content-Type"]`,
   `expose_headers=["X-Request-ID"]`).
7. Adds `RequestContextMiddleware` last so it is outermost and every response (including CORS
   preflights and errors) receives a request ID and access log entry.
8. Registers exception handlers and the health, incident and model routers.

The factory enables isolated test apps and future alternate configurations without global state
beyond logging.

### 2.3 Entry points

- `integrai_api.main:app = create_app()` for `uvicorn integrai_api.main:app`.
- `integrai_api/__main__.py:main()` loads settings, creates the app, runs `uvicorn.run` with
  `host`/`port` from settings, `log_config=None`, `access_log=False`, `server_header=False`.
  The container command is `python -m integrai_api`.

### 2.4 Request context and middleware (`core/request_context.py`, `core/middleware.py`)

- Pure ASGI middleware (not `BaseHTTPMiddleware`) handling only `scope["type"] == "http"`.
- Generates a fresh UUID4 per request; inbound `X-Request-ID` values are not trusted or reused.
- Stores ID in `request.state.request_id` and a `ContextVar` (`_request_id_var`) so log records
  emitted during the request inherit it via the formatter.
- Sets `X-Request-ID` on `http.response.start` via `MutableHeaders`.
- On normal completion emits one access log on `integrai.access`:
  `event=request_completed`, `request_id`, `method`, `path` (no query string), `status_code`,
  `duration_ms` (rounded to 2 decimals). Unhandled exceptions are logged only by the exception
  handler; the middleware re-raises without an access entry to avoid duplicates.
- Resets the context variable in `finally`.

### 2.5 Structured logging (`core/logging.py`)

- `JsonFormatter(service="integrai-api", environment=...)` emits single-line JSON with keys:
  `timestamp` (UTC ISO-8601 with milliseconds and `Z`), `level`, `logger`, `message`, `service`,
  `environment`, optional `request_id` (record attribute, else context), plus non-reserved `extra`
  fields and `exception` / `stack_info` when present.
- `configure_logging` installs a stdout `StreamHandler` on the root logger, clears existing
  handlers, sets level from settings, re-routes `uvicorn`, `uvicorn.error` to propagate through the
  JSON handler, disables `uvicorn.access`, and sets `httpx`, `httpx2`, `httpcore` to `WARNING` so
  URLs with query strings are not logged.

### 2.6 Errors (`core/errors.py`)

| Exception type            | Status | `error.code`         | `error.message`                                         |
| ------------------------- | ------ | -------------------- | ------------------------------------------------------- |
| `AppError`                | as set | as set (`ErrorCode`) | safe message supplied by raiser; logs at ERROR if ≥500 |
| `RequestValidationError`  | 422    | `validation_error`   | `Request validation failed.` with `details[]` of `location`, `message`, `type` (no raw input) |
| `StarletteHTTPException`  | as set | `not_found` / `method_not_allowed` / `http_error` | Fixed safe message; framework `detail` is not exposed; `Allow` and other headers preserved |
| `Exception`               | 500    | `internal_error`     | `An unexpected error occurred.`; exception + traceback logged with request ID |

Envelope: `{"error": {"code", "message", "request_id", "details"?}}`, always with a matching
`X-Request-ID` response header. `ErrorCode` values: `app_error`, `validation_error`, `not_found`,
`method_not_allowed`, `http_error`, `internal_error`.

### 2.7 MongoDB (`db/mongo.py`, `api/dependencies.py`)

`MongoManager(uri, database, connect_timeout_ms, server_selection_timeout_ms)` creates
`AsyncMongoClient` with `appname="integrai-api"`, `tz_aware=True` and the configured timeouts,
exposes `.database`, `async ping()` (`await client.admin.command("ping")`), and `async close()`.
`get_mongo_manager(request)` reads `request.app.state.mongo`, type-checks it and raises
`RuntimeError` if lifespan did not run. Tests override this dependency with a stub.

### 2.8 Health endpoints (`api/health.py`, `schemas/health.py`)

| Route               | 200 body                                                        | Non-200 body                                                       |
| ------------------- | --------------------------------------------------------------- | ------------------------------------------------------------------ |
| `GET /health/live`  | `{"status":"ok","service":"integrai-api","version":"0.1.0"}`     | — (405/404 via error envelope)                                     |
| `GET /health/ready` | `{"status":"ready","checks":{"mongodb":"ok"}}`                   | `503 {"status":"not_ready","checks":{"mongodb":"unavailable"}}`    |

Readiness catches `PyMongoError` and `TimeoutError`, logs `readiness_failed` at WARNING with
`dependency=mongodb`, and returns the 503 payload. Response schemas set `extra="forbid"`.

### 2.9 Python dependencies

Runtime: `fastapi 0.168.1`, `starlette 1.10.0`, `pydantic 2.14.4`, `pydantic-settings 2.16.4`,
`pymongo 4.20.3`, `uvicorn 0.58.0` (plus transitive `anyio`, `pydantic-core`, etc.). Dev group:
`pytest 9.2.0`, `httpx2 2.18.1` (required by Starlette 1.10 `TestClient`), `ruff 0.17.7`,
`mypy 2.5.0`. `uv.lock` pins the full graph.

## 3. Frontend design

### 3.1 Rendering and configuration

- Next.js 16.5.2 App Router; `src/app/layout.tsx` defines metadata/viewport and imports
  `globals.css`; `src/app/page.tsx` is the single `/` route, mostly server-rendered with one client
  island. `src/app/icon.svg` provides the favicon.
- Tailwind CSS v4 via `@tailwindcss/postcss`; design tokens (ink/mist/signal colours, display/serif
  and mono font stacks) are declared in `@theme` in `globals.css`; component classes `.hero-grid`
  and `.principles-grid` provide subtle background grids. Reduced-motion preferences are respected.
- `next.config.ts`: `output: 'standalone'`, `poweredByHeader: false`, `reactStrictMode: true`,
  `turbopack.root` pinned to the app directory, and security headers applied to all routes:
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`,
  `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`,
  `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`.
- TypeScript strict options include `strict`, `noUncheckedIndexedAccess`, `noImplicitOverride`,
  `noFallthroughCasesInSwitch`, `isolatedModules`, path alias `@/* -> src/*`.

### 3.2 Environment handling (`src/lib/env.ts`)

`normalizeApiBaseUrl(value)`:

- empty/whitespace/undefined → `http://localhost:8000`;
- otherwise must parse as an absolute URL with `http:` or `https:`;
- rejects credentials, query string or hash;
- strips trailing slash and returns the normalised URL; throws `Error` on invalid values.

`getApiBaseUrl()` reads `process.env.NEXT_PUBLIC_API_BASE_URL` (inlined at build time for client
code). In the Docker image it is passed as build arg to `next build`.

### 3.3 Readiness client (`src/lib/health.ts`)

- `parseReadinessPayload(value)`: runtime-narrows unknown JSON to `{status: 'ready'|'not_ready',
  checks: {mongodb: 'ok'|'unavailable'}}`; returns `null` otherwise.
- `fetchReadiness(baseUrl, {fetchImpl?, signal?})`:
  - `GET {baseUrl}/health/ready` with `Accept: application/json`, `cache: 'no-store'`.
  - Network failure (non-abort) → `{state:'unavailable', reason:'network', requestId:null}`.
  - Reads `x-request-id` header; parses JSON defensively (invalid JSON → `null`).
  - Invalid payload → `{state:'unavailable', reason:'unexpected_response', requestId}`.
  - `response.ok && status==='ready' && mongodb==='ok'` → `{state:'ready', requestId}`.
  - `status==='not_ready' || mongodb==='unavailable'` → `{state:'degraded', requestId}`.
  - `AbortError` is re-thrown so callers can ignore cancelled requests.

### 3.3a Model status client (`src/lib/model-status.ts`)

- `parseModelStatusPayload(value)`: runtime-narrows unknown JSON to `{available, provider, model,
  synthetic, reason}`; `synthetic` defaults to `false` when absent and all other fields are
  validated, returning `null` otherwise.
- `fetchModelStatus(baseUrl, {fetchImpl?, signal?})`:
  - `GET {baseUrl}/api/v1/model/status` with `Accept: application/json`, `cache: 'no-store'`.
  - Network failure (non-abort) → `{state:'error', reason:'network', requestId:null}`.
  - Non-OK response (including API error envelopes) → `{state:'error', reason:'api', requestId}`.
  - Invalid successful payload → `{state:'error', reason:'unexpected_response', requestId}`.
  - Valid payload → `{state:'loaded', status, requestId}`; `AbortError` is re-thrown.

### 3.4 Components

| Component        | Type   | Props / behaviour                                                                                 |
| ---------------- | ------ | ------------------------------------------------------------------------------------------------- |
| `Brand`, `BrandMark` | server | Inline SVG mark and IntegrAI wordmark                                                          |
| `SiteHeader`     | server | Sticky header, anchor navigation, neutral “Model status” link to `/#platform-status` (no hardcoded pending state) |
| `SectionIntro`   | server | Eyebrow, heading (with `id` for `aria-labelledby`), description; `inverted` theme                 |
| `CapabilityCard` | server | Numbered card with mandatory “Planned” badge, description and deliverable list                    |
| `PlatformStatus` | client | Live readiness and model-status card: loading; operational; degraded; unavailable (network / unexpected response / configuration); model status API failure; retry button; request-ID prefixes; displays provider, model, availability, synthetic flag and reason from `/api/v1/model/status` |
| `TriagePanel`    | server | Renders provider/model/synthetic metadata, completed nine-field triage sections, explicit unavailable/failed states, exact `DEMO OUTPUT — SYNTHETIC TRIAGE` warning when `synthetic` is true, and optional re-triage action/loading/error/success feedback |
| `IncidentDetail` | client | Loads incident detail, supports refresh and guarded “Run triage again” (`POST /api/v1/incidents/{id}/triage`) with duplicate-submission prevention and updates the view from the returned incident |

`PlatformStatus` holds separate readiness (`{phase:'loading'} | {phase:'settled', result:
ReadinessResult}`) and model (`ModelStatusResult`) state plus an `attempt` counter incremented by
retry, which re-runs the effect and fetches both endpoints in parallel. The effect creates an
`AbortController`, guards state updates with an `active` flag, and aborts on cleanup. Configuration
errors caught from `getApiBaseUrl()` map both results to configuration errors without any network
request.

`IncidentDetail` tracks re-triage state (`idle`, `running`, `success`, `error`) and a ref guard so
duplicate submissions cannot be started while a request is in flight; the response replaces the
incident detail without creating a new incident.

### 3.5 Page composition (`src/app/page.tsx`)

Sections: skip link; header with neutral model-status link; hero with headline, description, CTAs,
a notice that triage follows the configured provider (default unavailable, opt-in local mock output
clearly labelled synthetic, and an opt-in temporary Kaggle Qwen endpoint that is live-verified for
integration with no production SLA) plus `PlatformStatus`; “Platform blueprint” with four planned
capability cards and audience chips; “Design commitments” with four principles and the verified
model path; “Foundation status” with three columns (Built and available / In progress or planned /
Not enabled by default). The capability columns classify live-verified Qwen inference as built,
quantitative evaluation and permanent GPU hosting as planned, and generated reports, auth/tenant
management and billing as unavailable. The footer reiterates no real AI inference without a
verified provider. The landing page shows no fabricated statistics, customer logos or analytics;
real model output appears only in the incident detail view when the configured provider returns it.

### 3.6 Web dependencies

Runtime: `next 16.5.2`, `react 19.3.1`, `react-dom 19.3.1`. Dev: TypeScript `5.9.3`,
`tailwindcss`/`@tailwindcss/postcss 4.3.5`, `postcss 8.5.35`, `eslint 9.39.5`,
`eslint-config-next 16.5.2`, `prettier 3.10.3`, `vitest 4.1.12`, `vite 8.4.4`,
`@vitejs/plugin-react 5.2.0`, `jsdom 27.4.0`, `@testing-library/react 16.3.3`,
`@testing-library/jest-dom 6.9.1`, `@testing-library/dom 10.4.2`, `@types/node 20.19.43`,
`@types/react 19.3.4`, `@types/react-dom 19.3.0`. Exact versions are pinned in `package.json`;
`package-lock.json` locks the transitive tree.

## 4. Infrastructure design

### 4.1 Dockerfiles

**API** (`apps/api/Dockerfile`): `python:3.13-slim`; installs `uv 0.9.15` from
`ghcr.io/astral-sh/uv:0.9.15`; creates system user `integrai` (uid/gid 1001); copies
`pyproject.toml`, `uv.lock`, `.python-version`; `uv sync --frozen --no-dev --no-install-project`;
copies `src` with ownership; `uv sync --frozen --no-dev`; `USER integrai`; `EXPOSE 8000`;
`CMD ["python", "-m", "integrai_api"]`.

**Web** (`apps/web/Dockerfile`): three stages on `node:20.19.0-bookworm-slim`.
`deps`: `npm ci --no-audit --no-fund` from lockfile. `builder`: accepts
`NEXT_PUBLIC_API_BASE_URL` build arg (default `http://localhost:8000`), copies deps and sources, runs
`npm run build`. `runner`: creates `nextjs` user (uid/gid 1001), copies `.next/standalone` and
`.next/static`, sets `NODE_ENV=production`, `HOSTNAME=0.0.0.0`, `PORT=3000`, `USER nextjs`,
`CMD ["node", "server.js"]`.

Both `.dockerignore` files exclude local env files, caches, tests and build artefacts as
appropriate.

### 4.2 Docker Compose (`docker-compose.yml`)

| Service | Image / build           | Environment (from `.env`, defaults in compose)                                        | Ports                         | Health check |
| ------- | ----------------------- | ------------------------------------------------------------------------------------- | ----------------------------- | ------------ |
| `mongo` | `mongo:8.0`             | root user/password, app user/password, database; mounts `mongo_data:/data/db` and `./infra/mongo/init.js:/docker-entrypoint-initdb.d/01-init.js:ro` | `127.0.0.1:${MONGO_PORT:-27017}:27017` | `mongosh` root ping, `db.adminCommand('ping').ok \| grep -q 1`; 10s interval, 5s timeout, 6 retries, 20s start period |
| `api`   | build `./apps/api`      | `INTEGRAI_ENVIRONMENT`, `INTEGRAI_LOG_LEVEL`, `INTEGRAI_HOST=0.0.0.0`, `INTEGRAI_PORT=8000`, `INTEGRAI_MONGODB_URI` (app user, `mongo:27017`, `authSource=<db>`), `INTEGRAI_MONGODB_DATABASE`, `INTEGRAI_CORS_ORIGINS`, `INTEGRAI_LOCAL_TENANT_ID` | `127.0.0.1:${API_PORT:-8000}:8000` | Python `urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=2)`; 10s interval, 5s timeout, 6 retries, 15s start period |
| `web`   | build `./apps/web`      | build arg `NEXT_PUBLIC_API_BASE_URL`                                                    | `127.0.0.1:${WEB_PORT:-3000}:3000` | Node `fetch('http://127.0.0.1:3000/')` non-OK fails; 15s interval, 5s timeout, 5 retries, 15s start period |

Dependencies: `api` waits for `mongo` healthy; `web` waits for `api` healthy. All three services
set `security_opt: [no-new-privileges:true]`. Named volume: `mongo_data`. Project name: `integrai`.

### 4.3 MongoDB bootstrap (`infra/mongo/init.js`)

Runs once when the data volume is first initialised. Reads `MONGO_APP_USERNAME`,
`MONGO_APP_PASSWORD`, `MONGO_DATABASE` from the container environment; throws if any is missing;
creates the application user in the application database with role
`[{role: "readWrite", db: appDatabase}]` unless it already exists. The root user is used only for
the container health check. Credential rotation after initialisation is manual (open operational
item).

### 4.4 Makefile

Targets: `help`, `env`, `setup`/`setup-api`/`setup-web`, `up`, `down`, `logs`, `ps`,
`compose-config`, `dev-api`, `dev-web`, `test`/`test-api`/`test-mongo`/`test-web`,
`lint`/`lint-api`/`lint-web`, `typecheck`/`typecheck-api`/`typecheck-web`, `format`, `format-check`,
`build`/`build-web`, `check`/`check-api`/`check-web`, `clean-tmp`. It exports project-local cache
variables (`UV_CACHE_DIR`, `npm_config_cache`, `npm_config_logs_dir` under `.tmp/`) and disables
telemetry/update notifications. `make up` creates `.env` from the example only if missing and
never overwrites an existing `.env`.

## 5. Test design

Backend (`apps/api/tests`): autouse fixture strips ambient env and restores logging state; `app`
and `client` fixtures build an isolated app with a stub URI, an in-memory incident repository
override and `TestClient(raise_server_exceptions=False)`. Unit suites cover settings validation and
masking, JSON formatter fields/context/exceptions, request IDs and access-log privacy, error
handlers, incident schema invariants (including nine-field `TriageResult` constraints, synthetic
metadata propagation and legacy null-result document compatibility), model-provider boundary
behaviour and incident service orchestration. Integration suites cover liveness, readiness
success/failure via a dependency-overridden stub, CORS allow/deny behaviour, incident HTTP
endpoints (validation, tenant scoping, triage states including synthetic labelling, re-triage,
storage outage, model status) and live MongoDB tests for ping and incident repository
round-trip/tenant isolation and triage updates, gated on `INTEGRAI_TEST_MONGODB_URI` (marked
`integration`). Frontend (`apps/web/tests`): Vitest + jsdom, setup registers jest-dom, cleanup and
mock restoration; tests cover URL normalisation, readiness and model-status parsing/fetching, all
`PlatformStatus` states including model loading/success/unavailable/API failure and retry, incident
parsers/validation/API helpers (nine-field and synthetic triage, re-triage success/failure),
triage panel fields and synthetic warning, the incident workspace
(loading/empty/list/validation/submit/errors), the incident detail view
(loading/completed/unavailable/failed/synthetic/not-found/errors, re-triage success/failure and
duplicate-submission prevention), plus page content/status integration.

## 6. CI design (`.github/workflows/ci.yml`)

Workflow `CI` on pushes to `main` and pull requests, `permissions: contents: read`, concurrency
cancel-in-progress. Jobs:

1. **backend** — Ubuntu runner, `mongo:8.0` service container with root credentials and health
   check; installs uv 0.9.15 and Python 3.13; in `apps/api` runs `uv sync --frozen`,
   `ruff format --check .`, `ruff check .`, `mypy src tests`, and `pytest` with
   `INTEGRAI_TEST_MONGODB_URI` pointing at the CI service container (CI uses the ephemeral root
   user; no production credentials). The test DB is `integrai_test`.
2. **frontend** — Node 20.19.0 with npm cache; in `apps/web` runs `npm ci --no-audit --no-fund`,
   `format:check`, `lint`, `typecheck`, `test`, `build` with
   `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.
3. **compose** — validates `docker compose config --quiet`.

The workflow was authored and syntax-checked locally but has not been executed on GitHub because
no remote is configured in this milestone.

## 7. Extension guide (planned work)

- **New API endpoint:** add a router module under `api/`, Pydantic request/response models under
  `schemas/`, business logic under a new `services/` package, data access under `db/` or
  `repositories/`. Register the router in `create_app` and add tests. Tenant-owned endpoints must
  depend on the planned principal/auth dependencies and tenant-scoped repositories before merge.
- **New Pydantic setting:** add field with constraints and expose it through Compose and both
  `.env.example` files; add validation tests.
- **New frontend section/component:** add a server component under `components/`, keep
  interactivity isolated in small client components, add RTL tests for behaviour and copy that
  states implemented vs planned status.
- **Model gateway (future):** the protocol, typed request/result models and unavailable default
  adapter exist in `providers/model.py`; `TriageResult` is aligned with the nine-field
  `IncidentTriage` schema and `synthetic` metadata flows through `ModelProviderInfo`,
  `TriageState` and `ModelStatusResponse`. A future production Adaption Labs adapter must implement
  `ModelProvider` (including live `status()` and `aclose()`), require explicit verified
  configuration, stay unavailable by default and never fall back to another provider. The
  deterministic `MockModelProvider` is permitted only under ADR-0010 (explicit
  `INTEGRAI_MODEL_PROVIDER=mock` opt-in, dev-only, rejected in production, labelled synthetic,
  never evaluation evidence and never a fallback). The temporary Kaggle `QwenModelProvider` is
  permitted only under ADR-0011 (explicit `INTEGRAI_MODEL_PROVIDER=qwen`, bearer-protected
  `/health` and `/predict`, exact metadata and truncation verification, strict raw-output parsing,
  bounded async lifecycle, no fallback; Kaggle session expiry, changing tunnel URL and endpoint
  unavailability are known limits). It was verified live for one incident on 2026-12-18 over a
  temporary Pinggy HTTPS tunnel; that integration check is not accuracy or evaluation evidence.
  A future production adapter should replace the temporary Kaggle host behind the same
  `ModelProvider` contract. See ADR-0006/ADR-0009/ADR-0010/ADR-0011 and `docs/ml/` for the
  dataset schema and evaluation prerequisites.
