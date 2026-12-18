# High-Level Design — IntegrAI

- **Status:** Phase 1 foundation implemented; incident-workspace milestone and verified temporary
  model integration added. Planned components are labelled as such.
- **Last updated:** 2026-12-18.
- **Related documents:** [PRD.md](../product/PRD.md), [LLD.md](LLD.md),
  [ADRs](decisions/README.md), [THREAT_MODEL.md](../security/THREAT_MODEL.md),
  [EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md), [ML dataset docs](../ml/README.md).

> **Milestone update (2026-12-17):** An incident workspace is now implemented for the local
> single-workspace setup: `/incidents` and `/incidents/[id]` in the web app, `/api/v1/incidents`
> and `/api/v1/model/status` in the API, tenant-scoped MongoDB persistence (`incidents` collection
> with tenant-leading indexes), and an unavailable-by-default `ModelProvider` boundary. The local
> workspace identity is server-owned and is **not** OIDC/RBAC authentication; customer endpoints
> remain gated by ADR-0007. The sections below retain the Phase 1 foundation description and note
> the incident additions where relevant; see [ADR-0009](decisions/0009-incident-workspace-local-tenant-and-model-boundary.md).
> **Contract update (2026-12-17):** the runtime `TriageResult` is aligned with the nine-field
> `IncidentTriage` schema (including non-empty list constraints), and `TriageState`,
> `ModelProviderInfo` and `ModelStatusResponse` carry explicit `synthetic` metadata propagated by
> the incident service. [ADR-0010](decisions/0010-deterministic-mock-provider-policy.md) governs
> the dev-only, explicitly opt-in deterministic `MockModelProvider` (`INTEGRAI_MODEL_PROVIDER=mock`)
> that is clearly labelled synthetic, rejected in production, never evaluation evidence and never
> a fallback; `UnavailableModelProvider` remains the default.
> **Temporary hosting update (2026-12-18):**
> [ADR-0011](decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md) adds an
> explicitly opt-in `QwenModelProvider` for the unchanged `Qwen/Qwen3.5-2B` revision
> `15852e8c16360a2fea060d615a32b45270f8a8fc` LoRA adapter hosted temporarily in a Kaggle
> notebook. It exposes bearer-protected `/health` and `/predict`, verifies metadata and
> truncation, and passes raw output through strict backend parsing and schema validation. Live
> availability is probed through `/health`; there is no fallback to mock or unavailable as a
> substitute provider. Kaggle session expiry, changing tunnel URLs and endpoint unavailability are
> documented limits. A live end-to-end run against the Kaggle endpoint succeeded on 2026-12-18
> through a temporary authenticated HTTPS Pinggy tunnel: live status reported `qwen`, and a real
> SAP EWM incident was stored with a completed, validated nine-field triage and displayed in the
> incident detail UI (incident `25a3a919-7ee4-4c43-a12c-96415a8c9881`). This verifies the integration
> path only; model accuracy, quality, production availability and evaluation remain unverified.

## 1. Purpose and scope

This document describes the architecture of the IntegrAI foundation and the target architecture it
is designed to grow into. The repository is a two-application monorepo with a single datastore and a
local container topology. It includes the first incident workflow (submission, storage, listing,
detail and structured triage display), a temporary live-verified Qwen inference integration, and
still has **no production model service** and no customer authentication.

## 2. Architectural principles

- **Separation of concerns:** HTTP transport (`api`), configuration and cross-cutting concerns
  (`core`), datastore adapters (`db`) and contracts (`schemas`) are separate packages.
- **Strict typing and validation at boundaries:** Mypy strict for Python, TypeScript strict for the
  web app, Pydantic models for settings and API contracts.
- **Environment-based configuration:** no secrets or environment-specific URLs in source; settings
  are validated at startup and fail fast.
- **Safe by default:** safe error envelopes, restricted CORS, localhost-only local bindings,
  non-root containers, least-privilege database user, docs disabled in production.
- **Tenant isolation by design, enforced later:** tenant-owned incident records always carry
  `tenant_id`, repositories always filter by tenant and indexes lead with `tenant_id`. The current
  incident workspace uses a temporary server-owned local identity; OIDC and tenant-scoped RBAC
  remain mandatory before any customer or multi-tenant deployment.
- **Explicit model boundary:** one internal `ModelProvider` interface with an unavailable default
  and no generic LLM fallback. Synthetic output is prohibited in production paths; the dev-only,
  explicitly opt-in deterministic `MockModelProvider` is permitted only under ADR-0010, with
  explicit `synthetic` labelling, and is rejected in production.
- **Operability from day one:** structured JSON logs, request correlation, liveness/readiness
  separation and deterministic health contracts.
- **Minimal, independently deployable applications:** two apps, no speculative shared packages or
  microservices.

## 3. System context

```text
                         ┌──────────────────────────────────────────┐
                         │            Browser (user)                │
                         │  IntegrAI landing page + status card     │
                         └──────────────────┬───────────────────────┘
                                            │ HTTPS (local: HTTP on 127.0.0.1:3000)
                                            ▼
                         ┌──────────────────────────────────────────┐
                         │  apps/web — Next.js 16 (App Router)      │
                         │  React 19, strict TypeScript, Tailwind 4 │
                         │  Standalone Node server, non-root        │
                         └──────────────────┬───────────────────────┘
                                            │ Browser fetch GET /health/ready
                                            │ (CORS-restricted, localhost:8000)
                                            ▼
                         ┌──────────────────────────────────────────┐
                         │  apps/api — FastAPI on Uvicorn           │
                         │  Python 3.13, Pydantic, PyMongo async    │
                         │  Request ID, JSON logs, error envelope   │
                         └──────────────────┬───────────────────────┘
                                            │ MongoDB wire protocol, authSource=integrai
                                            ▼
                         ┌──────────────────────────────────────────┐
                         │  MongoDB 8.0 (mongo:8.0)                 │
                         │  Persistent volume mongo_data            │
                         │  App user: readWrite on integrai only    │
                         └──────────────────────────────────────────┘

  Planned (not present in Phase 1; shown for target context only):
    Browser → OIDC identity provider → API token validation → tenant-scoped services
    Incident services → evidence store (MongoDB, tenant-scoped) → model gateway → Adaption Labs
    specialised model endpoint (verified, credit-controlled)
```

The browser calls the API directly for readiness; there is no Next.js server-side proxy in Phase 1.
The web app is therefore a static/SSR presentation layer plus one client component that performs a
cross-origin `GET` request. The API is the only component that talks to MongoDB.

## 4. Container and component view (Phase 1, implemented)

### 4.1 Web application (`apps/web`)

| Component             | Responsibility                                                                                  |
| --------------------- | ----------------------------------------------------------------------------------------------- |
| App Router entry      | `src/app/layout.tsx`, `src/app/page.tsx`, `src/app/incidents/page.tsx`, `src/app/incidents/[id]/page.tsx`, `src/app/globals.css` — page shell, metadata, styles |
| Presentational UI     | `brand`, `site-header`, `site-footer`, `section-intro`, `capability-card`, `incident-labels`, `triage-panel` — server components (triage panel renders all nine fields, explicit states and the synthetic-output warning) |
| Live status component | `platform-status` (client component) — calls readiness and model status, renders loading/operational/degraded/unavailable/config-error states and model-provider metadata/errors, retry action |
| Incident components   | `incident-workspace` (submit form, list, validation/loading/empty/error states) and `incident-detail` (detail, not-found/loading/error, triage panel, guarded re-triage action) — client components |
| Library modules       | `lib/env.ts` — validates API base URL; `lib/health.ts` — readiness helpers; `lib/model-status.ts` — model-status parsing and API helper; `lib/incidents.ts` — incident parsers, validation and API helpers including re-triage |
| Edge/security config  | `next.config.ts` — `output: 'standalone'`, `poweredByHeader: false`, security headers            |

### 4.2 API application (`apps/api`)

| Module                    | Responsibility                                                                                   |
| ------------------------- | ------------------------------------------------------------------------------------------------ |
| `app.py`                  | Application factory `create_app`; lifespan owns MongoDB manager and incident repository; default `UnavailableModelProvider`; CORS + request context middleware; exception handlers; health, incident and model routers |
| `__main__.py` / `main.py` | Runtime entry points (`python -m integrai_api`, `uvicorn integrai_api.main:app`)                 |
| `core/config.py`          | Pydantic Settings (`INTEGRAI_*`), validation, secret masking, cached accessor                    |
| `core/request_context.py` | Context variable holding the current request ID                                                  |
| `core/middleware.py`      | ASGI middleware: UUID request ID, response header, access log with duration/path/status          |
| `core/logging.py`         | Standard-library JSON formatter, root logger configuration, quiet third-party loggers            |
| `core/errors.py`          | `AppError`, `ErrorCode` (including `storage_unavailable`), handlers, error envelope              |
| `db/mongo.py`             | `MongoManager`: async client lifecycle, database accessor, `ping()`, `close()`                   |
| `api/dependencies.py`     | FastAPI dependencies for MongoDB manager, settings, incident repository/service, model provider  |
| `api/health.py`           | `GET /health/live`, `GET /health/ready`                                                          |
| `api/incidents.py`        | `POST /api/v1/incidents`, `GET /api/v1/incidents`, `GET /api/v1/incidents/{id}`, `POST /api/v1/incidents/{id}/triage` |
| `api/model.py`            | `GET /api/v1/model/status`                                                                       |
| `providers/model.py`      | `ModelProvider` protocol with `status()`/`aclose()`, typed `TriageRequest`, `UnavailableModelProvider` |
| `providers/qwen.py`       | Opt-in temporary Kaggle Qwen provider: bearer auth, bounded HTTP timeouts, `/health` probe, `/predict` metadata/truncation checks, strict output parsing |
| `providers/mock.py`       | Opt-in dev-only deterministic synthetic `MockModelProvider`                                     |
| `providers/factory.py`    | Explicit provider selection with no silent fallback                                              |
| `providers/strict_output.py` | Strict raw JSON/single-fence parsing rejecting prose, duplicate keys, non-finite numbers and extra/invalid triage fields |
| `repositories/incidents.py` | Tenant-scoped `IncidentRepository` protocol and `MongoIncidentRepository` with tenant-leading indexes |
| `services/incidents.py`   | Incident orchestration: triage state handling, persistence, safe storage errors                   |
| `schemas/incident.py`     | Incident request/response, triage and persistence contracts with consistency validation          |
| `schemas/health.py`, `schemas/model.py` | Pydantic response contracts with `extra="forbid"`                                    |

### 4.3 Data store

MongoDB 8.0 with a named persistent volume and a bootstrap script. The application authenticates as
`integrai_app` (role `readWrite` on the `integrai` database only). The incident workspace uses an
`incidents` collection keyed by UUID string `_id`, with `tenant_id` on every document and the
compound indexes `tenant_created_at` (`tenant_id`, `created_at` descending) and `tenant_incident_id`
(`tenant_id`, `_id`). Database names follow `^[A-Za-z0-9_-]{1,63}$`.

### 4.4 Target components (planned, not implemented)

| Component                  | Intended responsibility                                                                     |
| -------------------------- | ------------------------------------------------------------------------------------------- |
| Identity adapter           | Validate OIDC tokens from the chosen provider; map claims to tenant and roles                |
| Authorisation policy       | Tenant-scoped RBAC checks for every tenant-owned endpoint                                   |
| Tenant-scoped repositories | Data access layer that always filters by tenant ID and enforces indexes/unique keys per tenant |
| Incident core              | Incident aggregates, evidence records, timeline, classification/severity records            |
| Ingestion service          | Validated intake of logs/evidence with limits and redaction hooks                           |
| Model gateway              | Single internal boundary implementing the future model interface, with credit controls      |
| Evaluation harness         | Offline/replay evaluation using the golden set and safety rubric (see evaluation plan)      |
| Report service             | Structured incident report assembly, review state and export                               |
| Observability backend      | Log aggregation, metrics and alerting for the platform itself                               |

## 5. Key flows

### 5.1 Startup and MongoDB lifecycle

1. `get_settings()` loads and validates `INTEGRAI_*` settings (required MongoDB URI, CORS origins,
   log level, limits). Invalid configuration stops startup with a validation error.
2. `create_app` configures JSON logging, builds the FastAPI app and registers middleware/handlers.
3. FastAPI lifespan creates one `MongoManager` (async PyMongo client) and stores it on
   `app.state.mongo`. The client connects lazily; no tenant data is touched.
4. On shutdown, the lifespan closes the client.

### 5.2 Request lifecycle

1. `RequestContextMiddleware` receives the request, generates a UUID request ID, binds it to a
   context variable and `request.state`, and wraps `send` to add `X-Request-ID` to the response.
2. CORS handling runs inside the request context so even preflight and error responses carry a
   request ID and follow the configured origin policy.
3. Routing dispatches to the endpoint. Validation failures, HTTP exceptions and unexpected errors
   are converted by the central handlers into the standard envelope with the same request ID.
4. The middleware emits one JSON access log entry (event `request_completed`) with method, path
   without query string, status code and duration. Request headers, bodies and query strings are not
   logged.

### 5.3 Readiness check

`GET /health/ready` resolves the `MongoManager` dependency and awaits `ping()` (MongoDB
`admin.command("ping")`). On success it returns 200 with `{"status":"ready","checks":{"mongodb":"ok"}}`.
On `PyMongoError`/`TimeoutError` it logs a warning and returns 503 with
`{"status":"not_ready","checks":{"mongodb":"unavailable"}}`. Liveness never touches dependencies.

### 5.4 Frontend connectivity flow

On mount (and on user retry), `PlatformStatus` reads `NEXT_PUBLIC_API_BASE_URL`, validates it,
calls `fetchReadiness` and `fetchModelStatus` in parallel, and maps readiness to one of: loading,
operational, degraded (API reachable, MongoDB not ready), unavailable (network failure, unexpected
payload, or invalid configuration). Model availability, provider, model name, synthetic status and
reason are rendered from `/api/v1/model/status`; loading and API failures are shown explicitly and
the mock provider is never assumed. An `AbortController` cancels in-flight requests on unmount.

## 6. Deployment topology

### 6.1 Local (implemented): Docker Compose

```text
Host 127.0.0.1
  :3000 ──► web  (node:20.19.0-bookworm-slim, standalone server, uid 1001, healthcheck GET /)
               depends_on: api (service_healthy)
  :8000 ──► api  (python:3.13-slim, uvicorn via python -m integrai_api, uid 1001, healthcheck GET /health/ready)
               depends_on: mongo (service_healthy)
  :27018*──► mongo (mongo:8.0, volume mongo_data, init.js app user, healthcheck ping via mongosh)
*Host port defaults to 27017 from .env.example; the local .env on the build machine used 27018
 because an unrelated host mongod already owned 27017. Inside the Compose network MongoDB is always
 mongo:27017.
```

- All services declare health checks; Compose orders startup by healthy dependencies.
- `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`) is a build argument baked into the
  browser bundle.
- All published ports bind to `127.0.0.1`. All services use `security_opt: no-new-privileges:true`.
- The API connects with `INTEGRAI_MONGODB_URI=mongodb://<app user>:<password>@mongo:27017/<db>?authSource=<db>`.

### 6.2 Production (planned, not implemented)

No cloud deployment exists in Phase 1. The intended production shape:

- Container images built from the same Dockerfiles, deployed to a managed container platform.
- TLS-terminating ingress/load balancer in front of web and API; only 443 exposed publicly.
- MongoDB as a managed replica set with per-environment credentials from a secrets manager,
  least-privilege users per service and encrypted backups.
- OIDC provider integration; API becomes the OAuth resource server; web uses the BFF/session pattern
  or token handling appropriate to the chosen provider (open decision).
- Model gateway calling only a verified Adaption Labs endpoint, with network egress restricted,
  credit budget alerts and circuit breaking.
- Centralised logs/metrics/traces, alerting and audit trail.

## 7. Security architecture

### 7.1 Implemented controls

Configuration validation, secret masking, safe error envelope, request correlation, JSON access
logs without sensitive fields, restricted CORS (`GET`/`POST` for configured origins), localhost-only
ports, non-root API/web containers, `no-new-privileges`, least-privilege MongoDB app user,
production-disabled API docs, web security headers, tenant-scoped incident repositories with a
server-owned local workspace identity, schema validation that rejects client-owned fields,
unavailable-by-default model provider, lockfiles, no committed secrets. The local incident
workspace is a pre-authentication exception for localhost development only. Details and residual
risks are in [THREAT_MODEL.md](../security/THREAT_MODEL.md).

### 7.2 Planned identity and access architecture (NOT implemented)

- **Identity:** OIDC authorisation-code flow with PKCE through a selected provider. The API validates
  JWT access tokens (issuer, audience, signature via JWKS, expiry, algorithm allow-list) and never
  trusts caller-supplied tenant IDs or roles.
- **Principal context:** a single `RequestContext`/principal object derived from validated claims
  containing user ID, tenant ID, roles/permissions and request ID, created by a dependency and
  required by every tenant-owned route.
- **Tenant-scoped RBAC:** roles such as `tenant_admin`, `responder`, `viewer` (proposal; final
  matrix open) mapped to permissions. Authorisation is enforced server-side per endpoint and per
  resource’s tenant ownership (object-level check).
- **Tenant isolation:** every tenant-owned document carries `tenant_id`; repositories require a
  tenant context and inject the filter; compound indexes lead with `tenant_id`; cross-tenant access
  is denied by default and covered by dedicated tests. Tenant identifiers are never accepted from
  request bodies for ownership decisions.
- **Audit:** security-relevant events (auth failures, role changes, data access to sensitive
  incident records) emitted as structured audit logs separate from access logs.
- **Gating rule:** customer or multi-tenant deployment of tenant-owned business data endpoints
  requires this architecture to be implemented and verified. The localhost-only incident workspace
  is a temporary exception recorded in ADR-0009.

## 8. Model integration architecture (boundary implemented; unavailable by default)

The model boundary exists in the backend with an explicit provider factory:

```text
Incident service
        │  TriageRequest (title, description, category, severity, service, environment)
        ▼
ModelProvider protocol  ──►  UnavailableModelProvider (default)
        │                    MockModelProvider (opt-in local-dev only; synthetic=true)
        │                    QwenModelProvider (opt-in temporary Kaggle endpoint; strict contract)
        │                    Future verified Adaption Labs adapter (not implemented)
        ▼
Typed TriageResult: incident_category, severity, summary, probable_root_causes
                    (cause/evidence/confidence), diagnostic_steps, recommended_actions,
                    missing_information, escalation_required, uncertainty_notes
                    (aligned with the nine-field IncidentTriage schema)
                    or explicit unavailable / failed triage state with no result
```

Incident records persist an explicit `triage` state (`unavailable`, `failed` or, only from an
available provider, `completed`), including `synthetic` metadata copied from the provider.
`GET /api/v1/model/status` reports the provider's availability and `synthetic` flag.
The future AI path remains deliberately isolated:

Rules for the boundary (see [ADR-0006](decisions/0006-model-integration-boundary.md),
[ADR-0009](decisions/0009-incident-workspace-local-tenant-and-model-boundary.md),
[ADR-0010](decisions/0010-deterministic-mock-provider-policy.md) and
[EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md)):

- Disabled by default; if no verified endpoint is configured, model-backed features report
  “unavailable/pending”. There is no generic external LLM fallback.
- No synthetic or cached model output in production paths. ADR-0010 governs the deterministic,
  dev-only, explicitly opt-in `MockModelProvider` clearly labelled `synthetic: true`, rejected in
  production, never used as evaluation evidence and never a fallback when real inference fails.
- Requests/responses are typed and validated; outputs must be structured, cite evidence and express
  uncertainty. The gateway never executes diagnostic actions.
- The temporary Kaggle Qwen provider implements this boundary for integration validation only
  (ADR-0011). It sends `Authorization: Bearer` to `/health` and `/predict`, verifies the exact
  response envelope and `model`/`model_revision`/`adapter`/`hit_max_new_tokens` metadata, rejects
  invalid/truncated/prose/duplicate-key/non-finite output, and never repairs or logs raw output.
  The Kaggle session can expire, its tunnel URL can change and the endpoint can be unavailable;
  there is no production SLA and no fallback provider. A live end-to-end run succeeded for one
  incident on 2026-12-18 over a temporary Pinggy HTTPS tunnel; that is integration evidence only,
  not accuracy, evaluation or production-availability evidence.
- Evaluation and tests use recorded fixtures/replays, never live credits by default; a credit-budget
  guard and explicit opt-in are required before any live call.
- Gateway authentication, egress restrictions, timeouts, retries with budgets and audit logging are
  requirements for the integration milestone, not present today.

## 9. Observability and operations

- **Logs:** stdout JSON objects with `timestamp`, `level`, `logger`, `message`, `service`,
  `environment`, optional `request_id` and event-specific fields. Access events use logger
  `integrai.access` and event `request_completed`; startup/shutdown events use `event: startup` /
  `shutdown`; readiness failures log `readiness_failed`.
- **Health:** liveness proves the process serves HTTP; readiness proves MongoDB command reachability.
  Compose uses readiness for the API health check and `/` for web.
- **Correlation:** `X-Request-ID` response header and log field; the web status card displays a short
  prefix of the request ID for support.
- **Metrics/tracing:** not implemented (planned). No Prometheus/OpenTelemetry backend in Phase 1.

## 10. Environments and configuration strategy

- Compose environment variables (root `.env`) configure ports, credentials and per-app settings;
  each app also has its own `.env.example` for host-based development.
- API settings are prefixed `INTEGRAI_`; only browser-safe values use `NEXT_PUBLIC_`.
- `INTEGRAI_ENVIRONMENT=production` disables interactive API docs and OpenAPI. Only `local`, `test`
  and `production` are accepted.
- No real secrets are stored in the repository or container images; local placeholders are clearly
  labelled. Production secret management is planned.

## 11. Architecture decisions and open items

Accepted decisions are recorded in [decisions/README.md](decisions/README.md). Outstanding
architecture decisions:

1. OIDC provider choice, token/session pattern for the web app and role/permission matrix.
2. Incident/evidence data model, retention and indexing strategy under multi-tenancy.
3. Ingestion protocol, size limits, redaction pipeline and quota model.
4. Model gateway deployment mode (in-process adapter vs. separate service) and the Adaption Labs
   endpoint contract once available.
5. Observability stack (logs/metrics/traces) and audit-log storage.
6. Production platform, secret manager and MongoDB hosting.
7. Node 24 upgrade timing and whether to migrate package management or keep npm.

## 12. Known limitations

See README “Known limitations” and the threat model. At architecture level: no auth/tenancy
enforcement exists yet, no business data model exists, and no production topology, observability
backend or production model service exists. A temporary Kaggle-hosted Qwen path was verified live
for one incident on 2026-12-18; production hosting, evaluation and permanent inference remain
future work.
