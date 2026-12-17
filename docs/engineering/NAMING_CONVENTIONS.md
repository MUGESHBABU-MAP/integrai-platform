# Naming Conventions — IntegrAI

Consistent names make the codebase predictable and searchable. Where tooling already enforces a
style (Ruff, Prettier, TypeScript), tooling wins; this document covers the choices tooling cannot.

## 1. Repository and files

- Top-level directories: lowercase, plural where they hold collections: `apps`, `docs`, `infra`.
- Application directories: short lowercase names: `web`, `api`.
- Documentation folders by topic: `product`, `architecture`, `security`, `model`, `engineering`.
- ADR files: `NNNN-short-kebab-title.md` (four-digit zero-padded sequence, lowercase kebab-case
  title), e.g. `0006-model-integration-boundary.md`.
- Configuration files use tool-standard names: `pyproject.toml`, `uv.lock`, `package.json`,
  `package-lock.json`, `tsconfig.json`, `next.config.ts`, `eslint.config.mjs`, `vitest.config.ts`,
  `docker-compose.yml`, `Dockerfile`, `Makefile`.
- Environment templates: `.env.example` at root and in each app; real env files are never committed.
- Shell/Docker files use `kebab-case` or tool-mandated names; Mongo init script is `init.js`.
- No spaces in file names; source file names are lowercase in Python, kebab-case for TS/TSX
  component and library modules (e.g. `platform-status.tsx`, `section-intro.tsx`).

## 2. Python (`apps/api`)

| Element                     | Convention                        | Examples                                              |
| --------------------------- | --------------------------------- | ----------------------------------------------------- |
| Package / modules           | `snake_case`, short               | `integrai_api`, `request_context.py`, `mongo.py`      |
| Classes / exceptions        | `PascalCase`                      | `MongoManager`, `AppError`, `RequestContextMiddleware` |
| Functions / methods         | `snake_case`, verb-first          | `create_app`, `configure_logging`, `get_settings`     |
| Constants                   | `UPPER_SNAKE_CASE`                | `SERVICE_NAME`, `TEST_MONGODB_URI`                    |
| Private helpers/attributes  | leading underscore                | `_error_response`, `_client`                          |
| Pydantic models             | `PascalCase`, noun + role         | `Settings`, `LiveResponse`, `ReadinessResponse`       |
| Enum members                | `UPPER_SNAKE_CASE`                | `ErrorCode.INTERNAL_ERROR`                            |
| Log event names             | `snake_case` verb/event           | `request_completed`, `readiness_failed`, `startup`    |
| Test files                  | `test_<module>.py`                | `test_config.py`, `test_health.py`                    |
| Test functions              | `test_<behaviour>`                | `test_readiness_reports_ready_when_mongodb_responds`  |

Rules of thumb: booleans start with `is_`/`has_`/`allow_`/`enable_`; async functions keep ordinary
verb names (`ping`, not `ping_async`); avoid abbreviations except well-known ones (`db`, `api`,
`uri`, `id`, `ms`, `cors`, `mongo`).

## 3. TypeScript / React (`apps/web`)

| Element                     | Convention                        | Examples                                              |
| --------------------------- | --------------------------------- | ----------------------------------------------------- |
| Component files             | `kebab-case.tsx`                  | `platform-status.tsx`, `capability-card.tsx`          |
| Component functions/exports | `PascalCase`                      | `PlatformStatus`, `CapabilityCard`, `HomePage`        |
| Hooks                       | `use` + `PascalCase`              | `useEffect` (none custom yet)                         |
| Library modules             | `kebab-case.ts`                   | `env.ts`, `health.ts`                                 |
| Functions/variables         | `camelCase`                       | `fetchReadiness`, `parseReadinessPayload`, `baseUrl`  |
| Types/interfaces            | `PascalCase`, noun                | `ReadinessResult`, `PlatformState`, `Tone`            |
| Module constants            | `UPPER_SNAKE_CASE`                | `DEFAULT_API_BASE_URL`, `TONES`, `BASE_URL` (tests)   |
| Test files                  | `<subject>.test.ts(x)`            | `health.test.ts`, `platform-status.test.tsx`          |
| CSS tokens / classes        | Tailwind tokens `--color-*`; utility classes; custom component classes kebab-case | `--color-signal-400`, `.hero-grid` |

Rules of thumb: event handlers are `handleX` or inline callbacks; boolean props/variables read as
predicates (`isLoading`, `inverted`, `disabled`); no abbreviations that obscure meaning. Server
components need no suffix; the single client component declares `'use client'` at the top.

## 4. HTTP API and JSON

- Routes: lowercase plural resource nouns; health endpoints grouped by prefix:
  `/health/live`, `/health/ready`. Future resources use `/api/v1/<resource>` (planned; version
  prefix open until the first business endpoint).
- Route paths use kebab-case for multi-word segments; path parameters are `{snake_case}` in
  OpenAPI terms (e.g. `incident_id`). No verbs in resource paths; actions as sub-resources.
- JSON fields: `snake_case` (`request_id`, `status_code`, `checks`, `mongodb`, `duration_ms`).
- Error envelope: `{"error": {"code", "message", "request_id", "details"?}}`; codes are
  lowercase `snake_case` (`not_found`, `validation_error`, `internal_error`).
- Timestamps in APIs/logs are UTC ISO-8601 (`Z` suffix); durations include units (`duration_ms`).
- Headers: standard casing in documentation (`X-Request-ID`, `Content-Type`); HTTP is
  case-insensitive.

## 5. Environment variables and configuration

- API runtime settings: prefix `INTEGRAI_` in upper snake case, mapped to lowercase Settings fields:
  `INTEGRAI_MONGODB_URI` → `mongodb_uri`, `INTEGRAI_CORS_ORIGINS` → `cors_origins`.
- Browser-visible web variables: `NEXT_PUBLIC_` prefix only; never secrets.
- Compose-only variables have no prefix unless shared: `MONGO_*`, `API_PORT`, `WEB_PORT`,
  `COMPOSE_PROJECT_NAME`.
- Test-gated variables: `INTEGRAI_TEST_*` (currently `INTEGRAI_TEST_MONGODB_URI`,
  `INTEGRAI_TEST_MONGODB_DATABASE`); excluded from ambient-env stripping in fixtures.

## 6. Data and storage (future guidance)

- MongoDB database: `integrai` (application), `<name>_test` for tests; names match
  `^[A-Za-z0-9_-]{1,63}$`.
- Collections: plural `snake_case` (`incidents`, `evidence_items`, `incident_reports`).
- Tenant-owned documents carry `tenant_id`; timestamps `created_at`/`updated_at` in UTC; indexes
  are named explicitly with a leading `tenant_id` where applicable.
- Model names/versions reported in results use the exact provider identifiers.

## 7. Infrastructure and process names

- Compose project: `integrai`; services: `mongo`, `api`, `web`; volume: `mongo_data`; network
  default.
- Docker/local users: `integrai` (API container, uid/gid 1001), `nextjs` inside the web container
  (uid/gid 1001), Mongo users `integrai_root` (local root) and `integrai_app` (application user).
- Make targets: lowercase verbs/nouns (`check`, `test-mongo`, `compose-config`, `build-web`).
- Git branches: `feat/...`, `fix/...`, `docs/...`, `chore/...`; commit types per Conventional
  Commits with optional lowercase scopes (`api`, `web`, `infra`, `docs`, `security`, `model`).
- Loggers: `integrai.api` (application) and `integrai.access` (request access events); event names
  `snake_case`.
- Model terminology: “specialised model” (Adaption Labs), “model boundary/gateway”; avoid calling
  planned capabilities “AI-powered” without evidence.
