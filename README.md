# IntegrAI

IntegrAI is an enterprise technical incident intelligence platform. Its long-term goal is to help
operations, SRE, engineering, SAP/integration and managed-service teams understand technical
failures, reason about probable root causes with explicit uncertainty, recommend safe diagnostic
steps and produce structured incident reports.

> **Current status: Phase 1 engineering foundation.** This repository contains a working Next.js
> frontend, FastAPI backend, MongoDB wiring, Docker Compose stack, automated tests and CI
> configuration. **No AI model is integrated yet.** No trained model or verified inference endpoint
> exists, no AI inference runs in this codebase, and no incident workflows are enabled.

## What exists today

| Area                | Status in this milestone                                                                      |
| ------------------- | --------------------------------------------------------------------------------------------- |
| Web application     | Next.js App Router landing page, responsive layout, live backend readiness card               |
| API application     | FastAPI app factory, liveness/readiness endpoints, request IDs, JSON logs, safe error envelope |
| MongoDB             | Async PyMongo lifecycle manager, ping validation, least-privilege application user for local  |
| Local infrastructure| Docker Compose for `mongo`, `api`, `web` with health checks, persistent volume, localhost ports |
| Quality             | Pytest, Vitest, React Testing Library, Ruff, Mypy (strict), ESLint, Prettier, production build |
| CI configuration    | GitHub Actions workflow for backend, frontend and Compose validation (not yet executed remotely) |
| Documentation       | PRD, HLD, LLD, ADRs, threat model, evaluation plan, coding/naming/testing standards            |

**Not available today:** incident management workflows, log/evidence ingestion, AI inference,
model training, external LLM calls, fake or simulated AI output, authentication provider
integration, tenant-owned business data endpoints, billing, subscriptions and cloud deployment.
See [PRD.md](docs/product/PRD.md) for the product boundary and [HLD.md](docs/architecture/HLD.md)
for the architecture.

## Technology stack

| Layer      | Technology                                                                              |
| ---------- | --------------------------------------------------------------------------------------- |
| Frontend   | Next.js 16.5.2 (App Router, Turbopack build), React 19.3.1, TypeScript 5.9.3 (strict), Tailwind CSS 4.3.5 |
| Backend    | Python 3.13, FastAPI 0.168.1, Starlette 1.10.0, Pydantic 2.14.4, Pydantic Settings 2.16.4, Uvicorn 0.58.0 |
| Database   | MongoDB 8.0 (`mongo:8.0` image), PyMongo 4.20.3 async driver                             |
| Runtime    | Node.js 20.19.0 (`.nvmrc`), Python 3.13.x, uv 0.9.15 for Python dependency management    |
| Tooling    | Ruff, Mypy (strict), Pytest, ESLint, Prettier, Vitest, React Testing Library, Docker Compose |
| CI         | GitHub Actions workflow in `.github/workflows/ci.yml`                                    |

### Runtime note (Node 24)

The project brief preferred reusing an existing Node 24 installation. On the machine used to build
this foundation, Volta was absent and the available Node versions were v20.19.0 (active) and a
Homebrew v23.3.0 that recent Vitest and jsdom releases do not support. Node 20.19.0 satisfies the
engine requirements of Next.js 16, Vitest 4 and jsdom 27 and is what the project pins in `.nvmrc`,
`package.json` and both Dockerfiles. Upgrading to Node 24 is a low-risk follow-up that has not been
performed in this milestone. ESLint is pinned to 9.39.5 because `eslint-config-next@16.5.2` bundles
plugins whose peer ranges still exclude ESLint 10; npm therefore prints a deprecation notice for
ESLint 9.

## Repository layout

```text
integrai/
├── apps/
│   ├── api/                     FastAPI backend (independently installable Python package)
│   │   ├── src/integrai_api/    application code (api, core, db, schemas)
│   │   ├── tests/               unit/ and integration/ Pytest suites
│   │   ├── Dockerfile
│   │   ├── pyproject.toml       dependencies, Ruff, Mypy, Pytest configuration
│   │   └── uv.lock
│   └── web/                     Next.js frontend (independently managed npm package)
│       ├── src/app/             App Router entry points and global styles
│       ├── src/components/      reusable presentational and client components
│       ├── src/lib/             environment and readiness API helpers
│       ├── tests/               Vitest + React Testing Library suites
│       ├── Dockerfile
│       └── package.json / package-lock.json
├── docs/
│   ├── product/PRD.md
│   ├── architecture/HLD.md, LLD.md, decisions/README.md + ADR-0001 … ADR-0008
│   ├── security/THREAT_MODEL.md
│   ├── model/EVALUATION_PLAN.md
│   └── engineering/CODING_STANDARDS.md, NAMING_CONVENTIONS.md, TESTING_STRATEGY.md
├── infra/mongo/init.js          Local MongoDB bootstrap for the application user
├── .github/workflows/ci.yml     CI configuration
├── docker-compose.yml           Local stack: mongo, api, web
├── Makefile                     Common developer commands
├── .env.example                 Compose environment template
├── .editorconfig / .gitignore / .nvmrc
├── README.md / CONTRIBUTING.md / SECURITY.md
```

## Prerequisites

- **Docker** with Docker Compose v2+ (used to run the full local stack).
- For running checks or apps outside Docker:
  - **Python 3.13.x** and **uv** (tested with uv 0.9.15).
  - **Node.js 20.19+** and npm (tested with Node 20.19.0 / npm 10.8.2).
- **GNU Make** is convenient but optional; every command is also available directly.

## Quick start with Docker Compose

```bash
# 1. Create local environment file from the committed template
make env                # or: cp .env.example .env

# 2. Review .env: replace placeholder passwords if you wish, and change MONGO_PORT
#    if 127.0.0.1:27017 is already in use on your machine.

# 3. Build and start MongoDB, the API and the web app
make up                 # or: docker compose up --build -d

# 4. Check status (all three services should become healthy)
make ps                 # or: docker compose ps
```

Then open:

| Service        | URL                                   |
| -------------- | ------------------------------------- |
| Web app        | http://localhost:3000                 |
| API liveness   | http://localhost:8000/health/live     |
| API readiness  | http://localhost:8000/health/ready    |
| API docs       | http://localhost:8000/docs (non-production only) |

All published ports bind to `127.0.0.1` only. The landing page’s **Platform status** card calls
`GET /health/ready` from the browser using the build-time `NEXT_PUBLIC_API_BASE_URL` and shows
loading, operational, degraded, unavailable and configuration-error states.

Useful commands: `make logs`, `make down` (keeps the MongoDB volume), `make compose-config`.

> The `.env` file is git-ignored. The placeholder credentials in `.env.example` are for local
> development only. `docker compose down -v` deletes the local MongoDB volume and re-runs
> `infra/mongo/init.js` on the next start.

If host port `27017` is already occupied (for example by another local MongoDB), set
`MONGO_PORT=27018` in `.env`. Inside Compose, the API always connects to `mongo:27017`.

## Local development without containers

Install everything (uses project-local dependency folders):

```bash
make setup              # uv sync --frozen in apps/api, npm ci in apps/web
```

Run each service (with MongoDB available, e.g. `docker compose up -d mongo`):

```bash
# API — reads INTEGRAI_* variables from the environment or apps/api/.env
make dev-api            # cd apps/api && uv run python -m integrai_api

# Web — reads NEXT_PUBLIC_API_BASE_URL from the environment or apps/web/.env.local
make dev-web            # cd apps/web && npm run dev
```

When running the API on the host against Compose MongoDB, use the host-mapped port in
`INTEGRAI_MONGODB_URI` (default `27017`, or your `MONGO_PORT`) and keep `authSource` equal to the
database name, e.g.
`mongodb://integrai_app:<password>@localhost:27017/integrai?authSource=integrai`.

## Environment configuration

Committed templates: `.env.example` (Compose), `apps/api/.env.example`, `apps/web/.env.example`.
Real `.env*` files are ignored by Git.

### Compose variables (root `.env`)

| Variable                     | Default (example)                     | Purpose                                                       |
| ---------------------------- | ------------------------------------- | ------------------------------------------------------------- |
| `COMPOSE_PROJECT_NAME`       | `integrai`                            | Compose project name                                          |
| `MONGO_ROOT_USERNAME`        | `integrai_root`                       | Local root user created by the MongoDB image                  |
| `MONGO_ROOT_PASSWORD`        | `change-me-local-root-password`       | Local root password (used by the Mongo health check)          |
| `MONGO_APP_USERNAME`         | `integrai_app`                        | Application user created by `infra/mongo/init.js`             |
| `MONGO_APP_PASSWORD`         | `change-me-local-app-password`        | Application password (embedded in the API URI)                |
| `MONGO_DATABASE`             | `integrai`                            | Application database name                                     |
| `MONGO_PORT`                 | `27017`                               | Host port bound to MongoDB (127.0.0.1 only)                   |
| `API_PORT`                   | `8000`                                | Host port bound to the API (127.0.0.1 only)                   |
| `WEB_PORT`                   | `3000`                                | Host port bound to the web app (127.0.0.1 only)               |
| `INTEGRAI_ENVIRONMENT`       | `local`                               | API environment: `local`, `test` or `production`              |
| `INTEGRAI_LOG_LEVEL`         | `INFO`                                | API log level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `INTEGRAI_CORS_ORIGINS`      | `http://localhost:3000`               | Comma-separated browser origins allowed to call the API       |
| `NEXT_PUBLIC_API_BASE_URL`   | `http://localhost:8000`               | Browser-visible API base URL, baked in at web build time      |

### API settings (`INTEGRAI_*`)

| Variable                                   | Required | Default                 | Validation                                                        |
| ------------------------------------------ | -------- | ----------------------- | ----------------------------------------------------------------- |
| `INTEGRAI_MONGODB_URI`                     | yes      | —                       | `mongodb://` or `mongodb+srv://` with a non-empty host/remainder; stored as `SecretStr` |
| `INTEGRAI_MONGODB_DATABASE`                | no       | `integrai`              | `^[A-Za-z0-9_-]{1,63}$`                                           |
| `INTEGRAI_MONGODB_CONNECT_TIMEOUT_MS`      | no       | `3000`                  | 250–60000                                                         |
| `INTEGRAI_MONGODB_SERVER_SELECTION_TIMEOUT_MS` | no   | `3000`                  | 250–60000                                                         |
| `INTEGRAI_CORS_ORIGINS`                    | no       | `http://localhost:3000` | One or more http(s) origins; no paths, credentials, queries or fragments |
| `INTEGRAI_ENVIRONMENT`                     | no       | `local`                 | `local`, `test`, `production`; production disables docs/OpenAPI    |
| `INTEGRAI_LOG_LEVEL`                       | no       | `INFO`                  | Case-insensitive, normalised to upper case                        |
| `INTEGRAI_HOST` / `INTEGRAI_PORT`          | no       | `127.0.0.1` / `8000`    | Port 1–65535                                                      |
| `INTEGRAI_APP_NAME`                        | no       | `IntegrAI API`          | 1–100 characters                                                  |

`NEXT_PUBLIC_*` variables are visible in the browser. Never place secrets in them. The web app
validates `NEXT_PUBLIC_API_BASE_URL` (absolute `http`/`https` URL; no credentials, query or hash)
and shows a configuration error state instead of making an invalid request.

## API contract summary

| Endpoint        | Success                                                        | Failure                                                        |
| --------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `GET /health/live`  | `200 {"status":"ok","service":"integrai-api","version":"0.1.0"}` | —                                                          |
| `GET /health/ready` | `200 {"status":"ready","checks":{"mongodb":"ok"}}`         | `503 {"status":"not_ready","checks":{"mongodb":"unavailable"}}` |

Every response carries an `X-Request-ID` header (a generated UUID). All errors use one envelope:

```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource was not found.",
    "request_id": "UUID",
    "details": []
  }
}
```

`details` is only present when meaningful (for example validation errors, which include location,
message and type but never the rejected raw value). Error codes: `app_error`, `validation_error`,
`not_found`, `method_not_allowed`, `http_error`, `internal_error`. Unexpected exceptions return a
generic 500 envelope while the details are logged server-side with the request ID.

CORS allows only configured origins, only the `GET` method and `Content-Type` request header, with
no credentials, and exposes `X-Request-ID`. Access logs are single-line JSON and contain method,
path (without query string), status, duration, request ID and event name; headers and request bodies
are not logged.

## Quality checks and tests

```bash
make check              # backend + frontend checks + Compose config validation
make check-api          # ruff format --check, ruff check, mypy src tests, pytest
make check-web          # prettier --check, eslint, tsc --noEmit, vitest, next build
make test-mongo         # live MongoDB integration test (needs INTEGRAI_TEST_MONGODB_URI)
make format             # auto-format both applications
```

Live MongoDB test example (host port matches Compose mapping):

```bash
cd apps/api
INTEGRAI_TEST_MONGODB_URI='mongodb://integrai_app:<app-password>@localhost:27017/integrai?authSource=integrai' \
INTEGRAI_TEST_MONGODB_DATABASE=integrai \
uv run pytest -m integration
```

Without `INTEGRAI_TEST_MONGODB_URI`, that single test is skipped by design. CI runs it against a
MongoDB service container. See [TESTING_STRATEGY.md](docs/engineering/TESTING_STRATEGY.md) for the
full approach and the latest verification results.

## Security posture

Implemented in this milestone: validated environment configuration, secret-masked MongoDB URI,
safe error responses, request correlation in logs, JSON access logs excluding query strings and
headers, restricted CORS, localhost-only port publishing, non-root API and web containers,
`no-new-privileges` on all Compose services, least-privilege MongoDB application user, security
headers on the web app, production-disabled API docs, lockfiles and pinned dependency versions, and
no committed secrets.

Designed but **not implemented**: OIDC authentication, tenant-scoped RBAC, tenant-owned data
endpoints, rate limiting, audit logging, secrets-manager integration, and any model-serving
controls. No tenant data endpoints are exposed before those controls exist. See
[SECURITY.md](SECURITY.md) and [THREAT_MODEL.md](docs/security/THREAT_MODEL.md).

## AI model boundary

No trained model, verified endpoint or evaluation results exist yet. The planned model integration
is an internal, provider-agnostic boundary that is unavailable unless a verified endpoint is
configured; there is no generic LLM fallback and no synthetic output. Development and tests must not
consume Adaption Labs credits. See
[ADR-0006](docs/architecture/decisions/0006-model-integration-boundary.md) and
[EVALUATION_PLAN.md](docs/model/EVALUATION_PLAN.md).

## Documentation map

- [docs/product/PRD.md](docs/product/PRD.md) — product requirements and Phase 1 scope
- [docs/architecture/HLD.md](docs/architecture/HLD.md) — high-level architecture
- [docs/architecture/LLD.md](docs/architecture/LLD.md) — low-level design and contracts
- [docs/architecture/decisions/README.md](docs/architecture/decisions/README.md) — architecture decisions
- [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) — threats, controls and gaps
- [docs/model/EVALUATION_PLAN.md](docs/model/EVALUATION_PLAN.md) — model evaluation and integration requirements
- [docs/engineering/CODING_STANDARDS.md](docs/engineering/CODING_STANDARDS.md)
- [docs/engineering/NAMING_CONVENTIONS.md](docs/engineering/NAMING_CONVENTIONS.md)
- [docs/engineering/TESTING_STRATEGY.md](docs/engineering/TESTING_STRATEGY.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md)

## Known limitations

- No Node 24 runtime was available; the project runs on Node 20.19.0 and needs a planned upgrade.
- ESLint 9.39.5 is pinned because of `eslint-config-next` peer ranges and emits a deprecation notice.
- The MongoDB container uses the official image’s default user rather than an explicitly non-root
  container user; the API and web containers run as non-root UID 1001.
- `infra/mongo/init.js` runs only when the data volume is first initialised; rotating credentials
  later requires an explicit MongoDB user update.
- The live MongoDB integration test is skipped unless `INTEGRAI_TEST_MONGODB_URI` is provided.
- No end-to-end browser test, coverage threshold or performance/security test suite exists yet.
- The CI workflow is committed but has not run on GitHub (no remote is configured in this milestone).
- `NEXT_PUBLIC_API_BASE_URL` is baked into the client bundle at build time, so changing it requires
  rebuilding the web image.
- Readiness only proves the API can authenticate and run a `ping` command against MongoDB; it does
  not validate business collections (none exist yet).
- The downloaded base images and dependencies are not pinned by digest/hash beyond lockfiles.

See the ADRs and [THREAT_MODEL.md](docs/security/THREAT_MODEL.md) for outstanding decisions.
