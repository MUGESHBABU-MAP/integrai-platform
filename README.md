# IntegrAI

IntegrAI is an enterprise technical incident intelligence platform. Its long-term goal is to help
operations, SRE, engineering, SAP/integration and managed-service teams understand technical
failures, reason about probable root causes with explicit uncertainty, recommend safe diagnostic
steps and produce structured incident reports.

> **Current status: foundation, incident workspace and verified model integration.** This
> repository contains a working Next.js frontend, FastAPI backend, MongoDB wiring, Docker Compose
> stack, automated tests and CI configuration. The incident workspace can submit, store, list and
> display technical incidents with an explicit triage state. **A real end-to-end inference run
> through the application succeeded on 2026-12-18** against the fine-tuned `Qwen/Qwen3.5-2B` LoRA
> adapter (`mugeshbabu/integrai-incident-intelligence`) hosted temporarily in a Kaggle GPU session
> and reached through an authenticated HTTPS tunnel. A real SAP EWM incident was stored and its
> completed nine-field triage was persisted and displayed (verified incident ID
> `25a3a919-7ee4-4c43-a12c-96415a8c9881`). This verifies the integration path only: production
> availability, accuracy, quality and evaluation remain unverified. The model provider still
> defaults to unavailable, and no AI analysis is fabricated. The runtime triage result is aligned
> with the nine-field `IncidentTriage` schema and provider status/triage carry explicit `synthetic`
> metadata. A deterministic, opt-in, dev-only synthetic `MockModelProvider`
> ([ADR-0010](docs/architecture/decisions/0010-deterministic-mock-provider-policy.md)) is
> implemented for local development only; it is clearly labelled synthetic, rejected in
> production and never counts as real inference or evaluation evidence. The temporary,
> explicitly opt-in Kaggle-hosted Qwen adapter provider and strict response contract
> ([ADR-0011](docs/architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md))
> are implemented and were verified live for one incident; the endpoint remains temporary, can
> expire or change URL, and has no production SLA. Dataset engineering is complete for 991
> validated examples; model accuracy, quality and evaluation have not been established.

## What exists today

| Area                   | Status in this milestone                                                                                   |
| ---------------------- | ---------------------------------------------------------------------------------------------------------- |
| Web application        | Next.js App Router landing page, incident workspace (`/incidents`), incident detail (`/incidents/[id]`), responsive layout, live readiness and model-status card |
| Incident workflow      | Submit technical incidents, store in MongoDB, list newest-first with status/severity/category/triage state, view all nine triage fields, run triage again from incident detail, and see a prominent synthetic-output warning for mock output; loading, empty, validation, not-found and error states |
| Model boundary         | `ModelProvider` protocol with `UnavailableModelProvider` default, opt-in dev-only synthetic `MockModelProvider`, opt-in temporary Kaggle-hosted `QwenModelProvider` with strict response validation, `synthetic` metadata and live availability via `GET /api/v1/model/status`; real Qwen inference verified end-to-end for one incident on 2026-12-18, with production availability and accuracy still unverified |
| Dataset engineering    | Independent `ml/` uv project (`integrai-ml`): raw-data audit, conservative cleaning, schema validation, taxonomy/severity analysis, grouped splits, leakage checks and reports |
| API application        | FastAPI app factory, liveness/readiness endpoints, incident endpoints, model status, request IDs, JSON logs, safe error envelope |
| MongoDB                | Async PyMongo lifecycle manager, tenant-scoped `incidents` collection with tenant-leading indexes, least-privilege application user for local use |
| Local infrastructure   | Docker Compose for `mongo`, `api`, `web` with health checks, persistent volume, localhost ports             |
| Quality                | Pytest, Vitest, React Testing Library, Ruff, Mypy (strict), ESLint, Prettier, production build              |
| CI configuration       | GitHub Actions workflow for backend, frontend and Compose validation (not yet executed remotely)           |
| Documentation          | PRD, HLD, LLD, ADRs (including ADR-0009), threat model, evaluation plan, ML dataset docs, engineering standards |

**Not available today:** production-grade or continuously available model hosting, evaluated triage
accuracy or quality, generated incident reports, model training in this repository, external paid
LLM calls, production mock/simulated output, authentication provider integration, customer tenant
management, OIDC/RBAC, log/evidence ingestion, billing, subscriptions and cloud deployment. The
temporary Kaggle Qwen path is verified for one live incident but remains temporary: the session can
expire, the tunnel URL can change and there is no production SLA or accuracy evaluation. The
incident workspace uses a temporary server-owned local tenant for local
development only (see [Security posture](#security-posture) and
[ADR-0009](docs/architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md)).
See [PRD.md](docs/product/PRD.md) for the product boundary and [HLD.md](docs/architecture/HLD.md)
for the architecture.

### Verified live integration (2026-12-18)

The verified path is:

`Next.js UI → FastAPI backend → bearer-authenticated HTTPS inference API → fine-tuned Qwen3.5-2B + IntegrAI LoRA → strict nine-field validation → MongoDB → incident detail UI`.

| Check | Verified result |
| --- | --- |
| Model identity | `Qwen/Qwen3.5-2B`, revision `15852e8c16360a2fea060d615a32b45270f8a8fc`, LoRA adapter `mugeshbabu/integrai-incident-intelligence` |
| Hosting | Kaggle GPU notebook exposing bearer-protected `/health` and `/predict` through a temporary authenticated HTTPS tunnel (Pinggy); the tunnel URL and bearer key are local-only and not recorded in Git |
| Local runtime | Docker Compose FastAPI API connected to the remote inference service |
| `GET /api/v1/model/status` | `available: true`, `provider: "qwen"`, `model: "Qwen/Qwen3.5-2B"`, `synthetic: false`, `reason: null` |
| Incident submission | HTTP 201 for a SAP S/4HANA → EWM outbound delivery IDoc status 51 incident |
| Persistence | Incident `25a3a919-7ee4-4c43-a12c-96415a8c9881` stored in MongoDB and retrieved through the API |
| Triage state | `status: "completed"`, `provider: "qwen"`, `synthetic: false`, `reason: null` |
| Structured output | All nine schema fields present: 3 root causes, 5 diagnostic steps, 5 recommended actions, 4 missing-information items, 3 uncertainty notes, `escalation_required: true` |
| UI | Incident detail page rendered the summary, root causes with evidence and confidence, diagnostics, actions, missing information, uncertainty notes and escalation status |

This is integration evidence only. It does not establish production availability, model accuracy,
quality, safety or evaluation results, and the temporary Kaggle endpoint has no SLA or automated
renewal. See [ADR-0011](docs/architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md)
and the [live runbook](docs/model/KAGGLE_QWEN_E2E_RUNBOOK.md).

## Technology stack

| Layer      | Technology                                                                              |
| ---------- | --------------------------------------------------------------------------------------- |
| Frontend   | Next.js 16.5.2 (App Router, Turbopack build), React 19.3.1, TypeScript 5.9.3 (strict), Tailwind CSS 4.3.5 |
| Backend    | Python 3.13, FastAPI 0.168.1, Starlette 1.10.0, Pydantic 2.14.4, Pydantic Settings 2.16.4, Uvicorn 0.58.0 |
| Database   | MongoDB 8.0 (`mongo:8.0` image), PyMongo 4.20.3 async driver                             |
| ML tooling | Python 3.13, `integrai-ml` 0.1.0, Pydantic 2.14.4, uv, Ruff, Mypy (strict), Pytest        |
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
│   │   ├── src/integrai_api/    application code (api, core, db, providers, repositories, schemas, services)
│   │   ├── tests/               unit/ and integration/ Pytest suites
│   │   ├── Dockerfile
│   │   ├── pyproject.toml       dependencies, Ruff, Mypy, Pytest configuration
│   │   └── uv.lock
│   └── web/                     Next.js frontend (independently managed npm package)
│       ├── src/app/             App Router entry points (/ , /incidents, /incidents/[id]) and styles
│       ├── src/components/      presentational, workspace, detail and triage components
│       ├── src/lib/             environment, readiness and incident API helpers
│       ├── tests/               Vitest + React Testing Library suites
│       ├── Dockerfile
│       └── package.json / package-lock.json
├── ml/                          IntegrAI dataset engineering project (`integrai-ml`, uv)
│   ├── src/integrai_ml/         audit, parsing, cleaning, schema, taxonomy, splitting, reporting, CLI
│   ├── tests/                   ML unit tests
│   ├── pyproject.toml / uv.lock
├── docs/
│   ├── product/PRD.md
│   ├── architecture/HLD.md, LLD.md, decisions/README.md + ADR-0001 … ADR-0009
│   ├── security/THREAT_MODEL.md
│   ├── model/EVALUATION_PLAN.md
│   ├── ml/README.md, DATASET_ENGINEERING_REPORT.md
│   └── engineering/CODING_STANDARDS.md, NAMING_CONVENTIONS.md, TESTING_STRATEGY.md
├── data/                        Local-only raw, processed and split datasets (git-ignored)
├── reports/                     Local-only dataset reports (git-ignored)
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

| Service               | URL                                              |
| --------------------- | ------------------------------------------------ |
| Web app               | http://localhost:3000                            |
| Incident workspace    | http://localhost:3000/incidents                  |
| API liveness          | http://localhost:8000/health/live                |
| API readiness         | http://localhost:8000/health/ready               |
| Incidents API         | http://localhost:8000/api/v1/incidents           |
| Model status API      | http://localhost:8000/api/v1/model/status        |
| API docs              | http://localhost:8000/docs (non-production only) |

All published ports bind to `127.0.0.1` only. The landing page’s **Platform status** card calls
`GET /health/ready` from the browser using the build-time `NEXT_PUBLIC_API_BASE_URL` and shows
loading, operational, degraded, unavailable and configuration-error states. The incident workspace
calls `GET/POST /api/v1/incidents` and `GET /api/v1/incidents/{id}` from the browser using the same
base URL.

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
                        # ML (optional): cd ml && uv sync --frozen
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
| `INTEGRAI_LOCAL_TENANT_ID`   | `local-dev`                           | Server-owned workspace identity for the local incident workspace; not authentication or RBAC |
| `INTEGRAI_QWEN_BASE_URL`     | blank                                 | Temporary Kaggle tunnel base URL; required only when `INTEGRAI_MODEL_PROVIDER=qwen` |
| `INTEGRAI_QWEN_API_KEY`      | blank                                 | Bearer token for `/health` and `/predict`; required only for `qwen`, secret and never logged |
| `INTEGRAI_QWEN_EXPECTED_ADAPTER` | blank                             | Adapter metadata identifier expected from the notebook's `/predict` response; required only for `qwen` |
| `INTEGRAI_QWEN_TIMEOUT_SECONDS` | `60`                               | Bounded `/predict` timeout (1–300 seconds)                    |
| `INTEGRAI_QWEN_HEALTH_TIMEOUT_SECONDS` | `5`                         | Bounded `/health` probe timeout (0.5–30 seconds)              |
| `INTEGRAI_QWEN_EXPECTED_MODEL` / `INTEGRAI_QWEN_EXPECTED_MODEL_REVISION` | `Qwen/Qwen3.5-2B` / `15852e8c16360a2fea060d615a32b45270f8a8fc` | Fixed base model/revision identity verified in `/predict` metadata |
| `NEXT_PUBLIC_API_BASE_URL`   | `http://localhost:8000`               | Browser-visible API base URL, baked in at web build time      |

Tunnel URLs (Cloudflare Quick Tunnel or Pinggy) are temporary per-session values. The verified
2026-12-18 run used a Pinggy HTTPS tunnel; that URL and its bearer key are not recorded in Git and
must never be treated as a permanent endpoint.

### API settings (`INTEGRAI_*`)

| Variable                                   | Required | Default                 | Validation                                                        |
| ------------------------------------------ | -------- | ----------------------- | ----------------------------------------------------------------- |
| `INTEGRAI_MONGODB_URI`                     | yes      | —                       | `mongodb://` or `mongodb+srv://` with a non-empty host/remainder; stored as `SecretStr` |
| `INTEGRAI_MONGODB_DATABASE`                | no       | `integrai`              | `^[A-Za-z0-9_-]{1,63}$`                                           |
| `INTEGRAI_MONGODB_CONNECT_TIMEOUT_MS`      | no       | `3000`                  | 250–60000                                                         |
| `INTEGRAI_MONGODB_SERVER_SELECTION_TIMEOUT_MS` | no   | `3000`                  | 250–60000                                                         |
| `INTEGRAI_CORS_ORIGINS`                    | no       | `http://localhost:3000` | One or more http(s) origins; no paths, credentials, queries or fragments |
| `INTEGRAI_LOCAL_TENANT_ID`                 | no       | `local-dev`             | `^[a-z0-9][a-z0-9_-]{0,63}$`; server-owned workspace identity for the local incident workspace, never accepted from a request |
| `INTEGRAI_ENVIRONMENT`                     | no       | `local`                 | `local`, `test`, `production`; production disables docs/OpenAPI    |
| `INTEGRAI_MODEL_PROVIDER`                  | no       | `unavailable`           | `unavailable`, `mock` or `qwen`; `mock` is rejected in production; no provider silently falls back |
| `INTEGRAI_QWEN_BASE_URL`                   | only for `qwen` | —                | http(s) base URL; rejects credentials, query strings and fragments; the Kaggle tunnel URL can change |
| `INTEGRAI_QWEN_API_KEY`                    | only for `qwen` | —                | `SecretStr` bearer token; masked in representations and never logged |
| `INTEGRAI_QWEN_EXPECTED_ADAPTER`           | only for `qwen` | —                | Adapter metadata identifier expected from `/predict`               |
| `INTEGRAI_QWEN_EXPECTED_MODEL`             | no       | `Qwen/Qwen3.5-2B`       | Expected model metadata; keep unchanged unless approved            |
| `INTEGRAI_QWEN_EXPECTED_MODEL_REVISION`    | no       | `15852e8c16360a2fea060d615a32b45270f8a8fc` | Expected base-model revision metadata |
| `INTEGRAI_QWEN_TIMEOUT_SECONDS`            | no       | `60`                    | 1–300 seconds                                                       |
| `INTEGRAI_QWEN_HEALTH_TIMEOUT_SECONDS`     | no       | `5`                     | 0.5–30 seconds                                                      |
| `INTEGRAI_LOG_LEVEL`                       | no       | `INFO`                  | Case-insensitive, normalised to upper case                        |
| `INTEGRAI_HOST` / `INTEGRAI_PORT`          | no       | `127.0.0.1` / `8000`    | Port 1–65535                                                      |
| `INTEGRAI_APP_NAME`                        | no       | `IntegrAI API`          | 1–100 characters                                                  |

`NEXT_PUBLIC_*` variables are visible in the browser. Never place secrets in them. The web app
validates `NEXT_PUBLIC_API_BASE_URL` (absolute `http`/`https` URL; no credentials, query or hash)
and shows a configuration error state instead of making an invalid request.

## Incident workspace

The workspace at `/incidents` submits and lists incidents; `/incidents/[id]` shows an incident’s
technical details and its triage state. The UI validates the same limits as the API, trims input,
shows per-field errors, records request IDs for failures, and distinguishes loading, empty,
not-found, validation, configuration and service-unavailable states.

### Incident API

| Endpoint                              | Success                                       | Notes |
| ------------------------------------- | --------------------------------------------- | ----- |
| `POST /api/v1/incidents`              | `201` incident record                         | Stores the incident; triage runs only when an available provider exists |
| `GET /api/v1/incidents`               | `200 {"items": [...], "total": n}`            | Newest first, scoped to the server-resolved workspace tenant; returns up to 200 records |
| `GET /api/v1/incidents/{incident_id}` | `200` incident record                         | Scoped to the workspace tenant; unknown or other-tenant IDs return `404` |
| `POST /api/v1/incidents/{incident_id}/triage` | `200` updated incident record          | Re-runs triage for the existing incident using the configured provider; updates `triage` and `updated_at` without creating a new incident; scoped to the workspace tenant |
| `GET /api/v1/model/status`            | `200 {"available": false, "synthetic": false, ...}` | Reports provider identity, model, synthetic flag and live availability (`unavailable` default; a configured `qwen` provider probes `/health` with a short timeout) |

Submission fields (`extra` fields are forbidden; client-supplied `tenant_id`, `status`, timestamps
or `triage` are rejected with `422`):

| Field         | Rules |
| ------------- | ----- |
| `title`       | Required, trimmed, 3–160 characters |
| `description` | Required, trimmed, 10–10,000 characters |
| `category`    | Required, trimmed, 2–100 characters; stored as supplied (no automatic relabelling) |
| `severity`    | Required: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` or `UNKNOWN` (case-insensitive input, returned upper case) |
| `service`     | Optional, trimmed, up to 120 characters; service or source system; blank becomes `null` |
| `environment` | Optional, trimmed, up to 120 characters; blank becomes `null` |
| `raw_logs`    | Optional, trimmed, up to 20,000 characters; newlines preserved; blank becomes `null` |

The API assigns the incident `id` (UUID string), server-owned `tenant_id` (not returned), `status:
"open"`, UTC timestamps and a `triage` object. Triage states are enforced by schema validation:

- `unavailable` — default when no provider is explicitly configured; `result` is `null`, `model`
  is `null`, and `reason` explains why no analysis was generated.
- `failed` — a configured provider returned an invalid response, invalid/truncated model output,
  mismatched metadata or an unexpected error; the incident is still stored, `result` is `null`,
  and only a safe generic reason is returned. Raw output is never repaired, synthesized or logged.
- `completed` — only from an available provider that returns a model identifier and a structured
  result aligned with the nine-field `IncidentTriage` schema: `incident_category`, `severity`,
  `summary`, `probable_root_causes` (each with `cause`, `evidence` and `confidence` of `LOW`,
  `MEDIUM` or `HIGH`), `diagnostic_steps`, `recommended_actions`, `missing_information`,
  `escalation_required` and `uncertainty_notes`. All list fields must be non-empty with bounded
  lengths and counts; extra fields are rejected. The backend accepts only raw JSON or one
  surrounding JSON Markdown fence and validates it strictly (no prose extraction, duplicate keys,
  `NaN`/`Infinity`, trailing data or truncation recovery).

Every triage state and model-status response includes `synthetic` (default `false`), copied from
the provider's metadata so deterministic synthetic output can never be mistaken for real
inference. Existing stored documents with a null result and no `synthetic` field remain valid and
default to `false`. Selecting `INTEGRAI_MODEL_PROVIDER=mock` in local development enables the
synthetic `MockModelProvider` (`provider: "mock"`, `model: "mock-incident-triage-v1"`,
`synthetic: true`); `unavailable` remains the default and `mock` is rejected in production.
Selecting `INTEGRAI_MODEL_PROVIDER=qwen` requires the temporary Kaggle base URL, API key and
expected adapter identifier; the provider probes bearer-protected `/health` and calls
bearer-protected `/predict` with the seven incident context fields, then verifies exact response
envelope and metadata (`model`, `model_revision`, `adapter`, `hit_max_new_tokens=false`) and strict
output. It never falls back to mock or unavailable as a substitute provider. Temporary-hosting
limits are documented in ADR-0011: the Kaggle session can expire, its tunnel URL can change, and
the endpoint can be asleep, slow, rate-limited or unavailable with no production SLA.

The detail view renders raw logs when supplied and renders the structured nine-field triage panel
only for `completed`, including a prominent `DEMO OUTPUT — SYNTHETIC TRIAGE` notice and explanation
whenever `synthetic` is true; `unavailable` and `failed` show an explicit explanation and no
fabricated analysis sections. Incident detail also provides a “Run triage again” action that posts
to `POST /api/v1/incidents/{incident_id}/triage`, shows loading and safe error states, prevents
duplicate submissions while running, and refreshes the detail from the returned incident without
creating a new record. The landing page status card fetches `GET /api/v1/model/status` and displays
the configured provider, model, availability, synthetic status and reason, including loading and
API failure states; it does not assume the mock provider is active.

> **Local pre-authentication limitation:** `INTEGRAI_LOCAL_TENANT_ID` is a temporary server-owned
> workspace identity for local development, not authentication or customer tenant isolation. The
> repository and indexes are tenant-scoped so identity can be added cleanly, but these endpoints
> must not be exposed beyond the local single-workspace setup before OIDC, RBAC and audit logging
> exist (see ADR-0007 and ADR-0009).

## API contract summary

| Endpoint        | Success                                                        | Failure                                                        |
| --------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `GET /health/live`  | `200 {"status":"ok","service":"integrai-api","version":"0.1.0"}` | —                                                          |
| `GET /health/ready` | `200 {"status":"ready","checks":{"mongodb":"ok"}}`         | `503 {"status":"not_ready","checks":{"mongodb":"unavailable"}}` |
| `POST /api/v1/incidents` | `201` incident record                                    | `422` validation error; `503` `storage_unavailable`            |
| `GET /api/v1/incidents` | `200` list envelope                                      | `503` `storage_unavailable`                                    |
| `GET /api/v1/incidents/{id}` | `200` incident record                                | `404` `not_found`; `503` `storage_unavailable`                 |
| `POST /api/v1/incidents/{id}/triage` | `200` updated incident record                 | `404` `not_found`; `503` `storage_unavailable`                 |
| `GET /api/v1/model/status` | `200` provider status                                 | —                                                              |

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
`not_found`, `method_not_allowed`, `http_error`, `storage_unavailable`, `internal_error`.
Unexpected exceptions return a generic 500 envelope while the details are logged server-side with
the request ID.

CORS allows only configured origins, the `GET` and `POST` methods and the `Content-Type` request
header, with no credentials, and exposes `X-Request-ID`. Access logs are single-line JSON and
contain method, path (without query string), status, duration, request ID and event name; headers
and request bodies are not logged.

## ML dataset engineering

The `ml/` project audits and prepares the raw incident-triage dataset for the future specialised
model without modifying the raw file, repairing malformed completions or relabelling records.

- Raw data: 1,000 source records, SHA-256 `92e2cc8e0c1d9887628496aeef4a11ef1d91483e4857376790527ab7b328efe0` (unchanged before and after).
- Routing: 991 validated triage examples, 5 malformed records quarantined, 4 unrelated policy
  records separated, 0 validation failures.
- Splits (seed 42, deterministic grouped allocation): 694 train / 150 validation / 147 test, with
  zero prompt-cluster, duplicate or near-duplicate leakage findings across splits.
- Reports: audit, schema, category/taxonomy proposal, severity imbalance and split/leakage reports
  under `reports/dataset/`; provenance manifests under `data/processed/` and `data/splits/`.
- Dataset artifacts and reports stay local (`data/**` and `reports/**` are git-ignored).

Full documentation, including known limitations (taxonomy proposal not human-approved, 609
composite-ambiguous records, severity imbalance with 14 LOW and 2 UNKNOWN examples, 8 records
flagged/quarantined for manual review) is in [docs/ml/README.md](docs/ml/README.md) and
[DATASET_ENGINEERING_REPORT.md](docs/ml/DATASET_ENGINEERING_REPORT.md).

Run ML checks and the pipeline from `ml/`:

```bash
cd ml
uv sync --frozen
uv run ruff format --check .
uv run ruff check .
uv run mypy src tests
uv run pytest
uv run integrai-ml prepare   # regenerates processed data, splits and reports; verifies raw hash
```

No Adaption Labs credits are consumed, no external paid LLM APIs are used, and no training or
optimisation work is performed by this repository.

## Quality checks and tests

```bash
make check              # backend + frontend checks + Compose config validation
make check-api          # ruff format --check, ruff check, mypy src tests, pytest
make check-web          # prettier --check, eslint, tsc --noEmit, vitest, next build
make test-mongo         # live MongoDB integration test (needs INTEGRAI_TEST_MONGODB_URI)
make format             # auto-format both applications
```

The backend test suite covers configuration, logging, middleware, error handling, incident schema
invariants, model-provider boundary behavior, incident service orchestration, HTTP incident routes
and CORS; an additional live MongoDB test verifies incident round-trip, tenant isolation and index
creation. The frontend suite covers environment validation, readiness and model-status clients,
incident parsers/API helpers including nine-field and synthetic triage plus re-triage, form
validation, the workspace, detail view, synthetic warning, re-triage success/failure and duplicate
submission prevention, triage panel and landing page.

Live MongoDB test example (host port matches Compose mapping; use `27018` if you mapped
`MONGO_PORT=27018`):

```bash
cd apps/api
INTEGRAI_TEST_MONGODB_URI='mongodb://integrai_app:<app-password>@localhost:27017/integrai?authSource=integrai' \
INTEGRAI_TEST_MONGODB_DATABASE=integrai \
uv run pytest -m integration
```

Without `INTEGRAI_TEST_MONGODB_URI`, the live MongoDB tests are skipped by design. CI runs them
against a MongoDB service container. See [TESTING_STRATEGY.md](docs/engineering/TESTING_STRATEGY.md)
for the full approach.

## Security posture

Implemented in this milestone: validated environment configuration, secret-masked MongoDB URI,
safe error responses, request correlation in logs, JSON access logs excluding query strings and
headers, restricted CORS (`GET`/`POST` for configured origins only), localhost-only port
publishing, non-root API and web containers, `no-new-privileges` on all Compose services,
least-privilege MongoDB application user, security headers on the web app, production-disabled API
docs, strict request validation that forbids client-owned fields, server-owned tenant assignment
with tenant-filtered repositories and tenant-leading indexes, safe provider failure handling
without leaking error details, lockfiles and pinned dependency versions, and no committed secrets.

**Temporary local-only arrangement:** the incident workspace is available before OIDC/RBAC as a
local development exception recorded in ADR-0009. It uses one server-owned workspace identity
(`INTEGRAI_LOCAL_TENANT_ID`) and must remain bound to localhost. It is not authentication, RBAC or
customer tenant isolation.

Designed but **not implemented**: OIDC authentication, tenant-scoped RBAC, audit logging, rate
limiting, secrets-manager integration, evidence-content encryption/redaction controls, and
model-serving controls. Any customer or multi-tenant deployment of incident endpoints requires
those controls first (ADR-0007 gate). See [SECURITY.md](SECURITY.md) and
[THREAT_MODEL.md](docs/security/THREAT_MODEL.md).

## AI model boundary

The backend implements one provider-agnostic internal boundary (`ModelProvider`) with an explicit
unavailable default (`UnavailableModelProvider`). The fine-tuned model is hosted outside this
repository. A real inference run through the application was verified on 2026-12-18, but no
production endpoint, accuracy result or evaluation has been established. `GET
/api/v1/model/status` reports the configured provider and live availability; incident submission
stores an explicit `unavailable` triage state with no result when unavailable, and provider
failures or invalid responses are recorded as `failed` without losing the incident. `TriageResult`
is aligned with the nine-field `IncidentTriage` schema, and provider status, triage state and
stored incidents carry explicit `synthetic` metadata. There is no generic LLM fallback.

Two explicit opt-in providers exist beyond the unavailable default:

- **Temporary Kaggle-hosted Qwen adapter** (`INTEGRAI_MODEL_PROVIDER=qwen`), governed by
  [ADR-0011](docs/architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md).
  It uses the unchanged base model `Qwen/Qwen3.5-2B` revision
  `15852e8c16360a2fea060d615a32b45270f8a8fc`, bearer-protected `/health` and `/predict`, bounded
  async HTTP client lifecycle, live `/health` probing, metadata/truncation verification and
  strict raw-output parsing before persisting. Mocked transport tests cover provider logic only;
  a real Kaggle end-to-end run was verified for one incident on 2026-12-18 through a temporary
  authenticated HTTPS tunnel (Pinggy), whose URL is not a permanent endpoint. Temporary-hosting
  limits remain: the Kaggle session expires, the tunnel URL changes and the endpoint can sleep or
  be unavailable; there is no production SLA.
- **Deterministic synthetic mock** (`INTEGRAI_MODEL_PROVIDER=mock`), governed by
  [ADR-0010](docs/architecture/decisions/0010-deterministic-mock-provider-policy.md). It is
  dev-only, clearly labelled `synthetic: true`, rejected in production, never evaluation evidence
  and never a fallback when another provider fails.

Development and tests must not consume Adaption Labs credits or paid services, must not load the
model on the local Mac, and must not update evaluation results without actual verified model
outputs. See
[ADR-0006](docs/architecture/decisions/0006-model-integration-boundary.md),
[ADR-0009](docs/architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md),
[ADR-0010](docs/architecture/decisions/0010-deterministic-mock-provider-policy.md),
[ADR-0011](docs/architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md)
and [EVALUATION_PLAN.md](docs/model/EVALUATION_PLAN.md).

## Documentation map

- [docs/product/PRD.md](docs/product/PRD.md) — product requirements and Phase 1 scope
- [docs/architecture/HLD.md](docs/architecture/HLD.md) — high-level architecture
- [docs/architecture/LLD.md](docs/architecture/LLD.md) — low-level design and contracts
- [docs/architecture/decisions/README.md](docs/architecture/decisions/README.md) — architecture decisions
- [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) — threats, controls and gaps
- [docs/model/EVALUATION_PLAN.md](docs/model/EVALUATION_PLAN.md) — model evaluation and integration requirements
- [docs/model/KAGGLE_QWEN_E2E_RUNBOOK.md](docs/model/KAGGLE_QWEN_E2E_RUNBOOK.md) — verified live Kaggle Qwen runbook, endpoint contract and repeat-run procedure
- [docs/ml/README.md](docs/ml/README.md) — ML dataset pipeline overview and reproduction commands
- [docs/ml/DATASET_ENGINEERING_REPORT.md](docs/ml/DATASET_ENGINEERING_REPORT.md) — dataset audit, cleaning, taxonomy, severity, split, leakage and reproducibility report
- [docs/engineering/CODING_STANDARDS.md](docs/engineering/CODING_STANDARDS.md)
- [docs/engineering/NAMING_CONVENTIONS.md](docs/engineering/NAMING_CONVENTIONS.md)
- [docs/engineering/TESTING_STRATEGY.md](docs/engineering/TESTING_STRATEGY.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md)

## Known limitations

- **Live integration verified once; no evaluation or production model service.** A real Qwen
  inference run completed, was persisted and was displayed on 2026-12-18, but there is no
  evaluated accuracy, quality or safety result and no production endpoint or SLA. Every incident
  is stored with triage `unavailable` unless a real or explicit mock provider is configured. The
  runtime `TriageResult` is aligned with the nine-field `IncidentTriage` schema. The opt-in
  local-dev `MockModelProvider` produces clearly labelled deterministic synthetic output only when
  explicitly enabled; it is not real inference and is rejected in production. The temporary
  Kaggle-hosted `QwenModelProvider` remains subject to Kaggle session expiry, changing tunnel URLs
  and endpoint unavailability, and a single verified incident is not an evaluation dataset.
- **Incident workspace is local-only and pre-authentication.** `INTEGRAI_LOCAL_TENANT_ID` is a
  server-owned workspace identity, not OIDC/RBAC; the API, web app and MongoDB must stay bound to
  localhost until the identity milestone. Incident listing is capped at 200 newest records and the
  lifecycle status is always `open` (no updates, assignment or resolution workflow yet).
- **Dataset limitations.** The 14-domain taxonomy is a proposal (609 composite-ambiguous records),
  raw categories are highly fragmented (852 labels, 790 singletons), severity is strongly
  imbalanced (HIGH 61.45%, LOW 1.41%, UNKNOWN 0.20%), and 8 flagged/quarantined records await
  manual review. No human review, provenance/licence audit or model evaluation has been recorded.
- No end-to-end browser test, coverage threshold or performance/security test suite exists yet.
- The live MongoDB integration tests are skipped unless `INTEGRAI_TEST_MONGODB_URI` is provided.
- The CI workflow is committed but has not run on GitHub (no remote is configured in this milestone).
- No Node 24 runtime was available; the project runs on Node 20.19.0 and needs a planned upgrade.
- ESLint 9.39.5 is pinned because of `eslint-config-next` peer ranges and emits a deprecation notice.
- The MongoDB container uses the official image’s default user rather than an explicitly non-root
  container user; the API and web containers run as non-root UID 1001.
- `infra/mongo/init.js` runs only when the data volume is first initialised; rotating credentials
  later requires an explicit MongoDB user update.
- `NEXT_PUBLIC_API_BASE_URL` is baked into the client bundle at build time, so changing it requires
  rebuilding the web image.
- Readiness only proves the API can authenticate and run a `ping` command against MongoDB; it does
  not validate business collections or indexes.
- The downloaded base images and dependencies are not pinned by digest/hash beyond lockfiles.

See the ADRs and [THREAT_MODEL.md](docs/security/THREAT_MODEL.md) for outstanding decisions.
