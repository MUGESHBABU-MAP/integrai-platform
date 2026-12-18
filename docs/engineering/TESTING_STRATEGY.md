# Testing Strategy — IntegrAI

- **Status:** describes the automated tests and quality gates implemented in the foundation,
  incident-workspace milestone, temporary Qwen provider and ML dataset/evaluation-harness work.
- **Last updated:** 2026-12-18.

## 1. Goals

- Protect the foundation and incident-workspace contracts: validated settings, safe error envelope,
  request correlation, log privacy, health semantics, tenant-scoped incident behaviour, honest
  triage states with no fabricated model output, incident form/parser/display states, and ML
  dataset integrity, schema validation, splitting and leakage checks.
- Keep the default test suites fast, deterministic and network-free.
- Prove real dependency connectivity and tenant isolation (MongoDB) in gated integration tests and
  in Compose/CI, not by mocking everything.
- Never spend Adaption Labs credits or call external LLMs/paid services in tests.

## 2. Test layers

| Layer | Tooling | Location | Network |
| ----- | ------- | -------- | ------- |
| Backend unit | Pytest | `apps/api/tests/unit/` | None |
| Backend HTTP/integration (stubbed dependencies) | Pytest + Starlette `TestClient` | `apps/api/tests/integration/test_health.py`, `test_incidents.py` | None |
| Backend live MongoDB | Pytest + `AsyncMongoClient` | `apps/api/tests/integration/test_mongo.py`, `test_incidents_mongo.py` | Compose/CI MongoDB, gated by `INTEGRAI_TEST_MONGODB_URI` |
| ML unit | Pytest | `ml/tests/` | None (pure pipeline functions and synthetic fixtures) |
| Frontend unit | Vitest (jsdom) | `apps/web/tests/env.test.ts`, `health.test.ts`, `model-status.test.ts`, `incidents-lib.test.ts` | None (fetch stubbed) |
| Frontend component/integration | Vitest + React Testing Library | `apps/web/tests/platform-status.test.tsx`, `page.test.tsx`, `triage-panel.test.tsx`, `incident-workspace.test.tsx`, `incident-detail.test.tsx` | None (fetch stubbed) |
| Build/type/static gates | `tsc --noEmit`, ESLint, Prettier, Ruff, Mypy (apps/api and ml), `next build` | both apps and ML | None |
| Compose validation | `docker compose config --quiet` | root | None |
| End-to-end browser / load / security scans | — | not implemented | — |

## 3. Backend tests

**Fixtures (`tests/conftest.py`)**

- `_isolate_process_state` (autouse): removes ambient `INTEGRAI_*` env vars except
  `INTEGRAI_TEST_*`, and saves/restores root logger handlers/level and `uvicorn.access` disabled
  state so logging configuration does not leak between tests.
- `test_settings`: `Settings(_env_file=None, environment="test", mongodb_uri=SecretStr(...),
  cors_origins=["http://testserver"])`.
- `app`: `create_app(test_settings)` with `get_incident_repository` overridden by an in-memory
  `InMemoryIncidentRepository`; `client`: `TestClient(app, raise_server_exceptions=False)` in a
  context manager so lifespan runs. No real MongoDB connection is opened because ping is lazy,
  readiness tests override `get_mongo_manager` with a stub and incident tests use the fake
  repository. `tests/fakes.py` also provides `FailingIncidentRepository` for storage-outage tests.

**Coverage map**

| Suite | What it proves |
| ----- | -------------- |
| `unit/test_config.py` | Prefixed env loading, comma-separated CORS parsing/normalisation, required MongoDB URI, scheme/host validation (`mongodb://`, `mongodb+srv://`, rejecting HTTP/PostgreSQL/empty), secret masking in repr, invalid origins rejected, invalid port/log level/database/timeout rejected |
| `unit/test_logging.py` | JSON fields and timestamp format, request ID inheritance from context, exception formatting |
| `unit/test_middleware.py` | Unique request IDs per response; access log is one JSON record with request ID/method/path/status/duration, and query-string tokens or Authorization headers never appear |
| `unit/test_errors.py` | `AppError` envelope with details; 404 and 405 envelopes and `Allow` header; framework HTTP detail not exposed; 422 validation details contain location/type but not raw input; unexpected exception returns generic 500 without internal message and logs server-side |
| `unit/test_incident_schemas.py` | Incident trimming/severity normalisation, blank optional handling, field limits, forbidden client-owned fields, triage state/result consistency |
| `unit/test_config.py` | Prefixed env loading, Mongo/CORS validation and masking, model-provider selection, Qwen configuration requirements, URL/timeout bounds and API-key masking |
| `unit/test_model_provider.py` | `UnavailableModelProvider` reports unavailable honestly and raises instead of fabricating triage; explicit factory selection |
| `unit/test_mock_model_provider.py` | Deterministic opt-in synthetic mock output, metadata labelling and request-driven deterministic fields |
| `unit/test_strict_output.py` | Strict raw JSON/single-fence parsing; rejects prose, duplicate keys, `NaN`/`Infinity`, extra/missing/invalid nine-field `TriageResult` data |
| `unit/test_qwen_provider.py` | Mocked HTTP transport only: bearer auth on `/health` and `/predict`, exact incident payload, live status/error mapping, timeouts, metadata mismatch, truncation, invalid envelopes/output, no secret/upstream-body leakage, client lifecycle, no mock fallback; not real inference |
| `unit/test_incidents_service.py` | Default unavailable triage state persisted, available-provider result stored, live provider status, provider-unavailable/failure handling without losing the incident, safe 503 storage errors, 404 not found, local tenant setting validation |
| `integration/test_health.py` | Liveness contract; readiness 200 with stub reachable; readiness 503 when stub raises `PyMongoError`; CORS allows configured origin and exposes `X-Request-ID`; unconfigured origin receives no allow-origin header |
| `integration/test_incidents.py` | Incident create/list/detail over HTTP, honest unavailable triage state, client-owned field rejection with no raw input echoed, tenant isolation across settings overrides, completed/failed triage with stub providers, safe 503 storage outage, model status default/injected, CORS POST preflight |
| `integration/test_model_provider_wiring.py` | Explicit app wiring for mock provider metadata and no mock fallback when a configured provider fails |
| `integration/test_mongo.py` | Real `MongoManager` connects, authenticates and pings a live MongoDB, then closes; asserts database handle name; skipped when `INTEGRAI_TEST_MONGODB_URI` is unset |
| `integration/test_incidents_mongo.py` | Real incident repository round-trip and tenant isolation in live MongoDB, plus tenant-leading index creation; skipped when `INTEGRAI_TEST_MONGODB_URI` is unset |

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
| `model-status.test.ts` | Unavailable and synthetic mock model-status parsing, strict exact backend fields, malformed payload rejection, model-status API fetch, network/API/unexpected-response failures, abort propagation |
| `platform-status.test.tsx` | Loading readiness and model status; operational state with unavailable provider (no mock assumption); active synthetic mock metadata; model status API/network failures; degraded/unexpected/config states; retry recovers both endpoints |
| `page.test.tsx` | Hero heading, provider-aware notice without hardcoded pending-AI claims, neutral model-status link, capability classification (live-verified inference built; evaluation and permanent hosting planned; reports/auth/billing unavailable), footer disclaimer, skip link, and live readiness/model-status integration |
| `incidents-lib.test.ts` | Incident/triage runtime parsers including all nine result fields and synthetic metadata, strict exact fields, list bounds and text lengths, consistency rejection, list payload parsing, form validation/trimmed payload, timestamp formatting, list/detail/create/re-triage API helpers, network/validation/404/503/500/unexpected-response mapping, abort propagation |
| `triage-panel.test.tsx` | All nine structured triage fields (summary, incident category, severity, root causes with supporting evidence/confidence, diagnostic steps, remediation actions, escalation required, missing information, uncertainty notes), exact synthetic warning and explanation only when synthetic, unavailable/failed explanations with no fabricated sections, empty-list states |
| `incident-workspace.test.tsx` | List loading/empty/rendered rows, load failure + request trace + retry, invalid API configuration, client validation, trimmed submit + list update + form reset, backend 422 field errors preserving values, 503 storage error, submit configuration error |
| `incident-detail.test.tsx` | Loading, full detail with completed triage, synthetic warning, unavailable/failed triage, not-found without retry, load failure + retry recovery, unexpected payload, invalid configuration, re-triage loading/success refresh, re-triage API failure preserving detail, duplicate-submission prevention |

Tests assert user-visible roles, text and request calls; they do not snapshot CSS. Visual review is
manual in a browser.

### 4.1 ML tests (`ml/tests/`)

Pure unit tests cover JSONL parsing, fence removal/normalisation, malformed/unrelated record
handling, schema validation, duplicate detection, taxonomy mapping, split leakage checks and split
reproducibility using synthetic fixtures. They never call Adaption Labs or any external service
and operate on temporary directories rather than modifying repository data.

## 5. How to run

```bash
# From repository root (project-local caches configured by Makefile)
make check-api      # ruff format --check, ruff check, mypy src tests, pytest
make check-web      # prettier --check, eslint, tsc --noEmit, vitest, next build
make test-mongo     # live MongoDB tests; requires INTEGRAI_TEST_MONGODB_URI
make check          # check-api + check-web + docker compose config --quiet

# Direct commands
cd apps/api && uv run pytest
cd apps/api && uv run pytest -m "not integration"        # unit + stubbed HTTP tests only
cd apps/api && INTEGRAI_TEST_MONGODB_URI='mongodb://integrai_app:<password>@localhost:27017/integrai?authSource=integrai' INTEGRAI_TEST_MONGODB_DATABASE=integrai uv run pytest
cd apps/web && npm test
cd apps/web && npm run test:watch

# ML project
cd ml && uv run pytest
cd ml && uv run ruff format --check . && uv run ruff check . && uv run mypy src tests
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
committed and locally syntax-checked against the configured `origin` remote
(`MUGESHBABU-MAP/integrai-platform`); it has not yet been observed running on GitHub.

## 7. Test data and isolation rules

- Never use real customer/incident data or real credentials in tests. Placeholder URIs/passwords are
  clearly non-production.
- Unit/component tests must not depend on ambient env vars, wall-clock timing, network or execution
  order.
- Backend tests that need a live dependency are marked `integration` and skipped unless their
  environment variable is set; CI sets it.
- Do not weaken assertions or skip tests to make a build pass; fix the cause or document the gate.

## 8. Current results and gaps

Latest local verification (2026-12-18) before the GitHub update:

- **Backend:** Ruff format/lint, Mypy (strict) and `251 passed, 2 skipped` (the two live-MongoDB
  tests skip without `INTEGRAI_TEST_MONGODB_URI`).
- **Live MongoDB integration:** the tenant-isolation/round-trip test in
  `test_incidents_mongo.py` passed against the Compose MongoDB in the dedicated `integrai_test`
  database, which was dropped and verified absent afterwards. The least-privilege app user is
  scoped to the application database, so this test needs credentials authorized on the test
  database (local root credentials or the CI user).
- **Frontend:** Prettier, ESLint, TypeScript (`tsc --noEmit`), 124 tests across 9 files and the
  Next.js production build passed; `/`, `/incidents` and `/incidents/[id]` compile.
- **ML:** Ruff format/lint, Mypy (strict), 51 tests and `uv.lock --locked` checks passed.
- **Compose/locks:** `docker compose config --quiet` passed; `uv lock --locked` passed for both
  the API and ML projects.
- **Live inference integration (manual, 2026-12-18):** a real Kaggle GPU-hosted
  `Qwen/Qwen3.5-2B` + `mugeshbabu/integrai-incident-intelligence` LoRA adapter was reached over a
  temporary authenticated HTTPS Pinggy tunnel from the Docker Compose API.
  `GET /api/v1/model/status` returned `available: true`, `provider: "qwen"`,
  `synthetic: false`, `reason: null`; a SAP EWM incident was created (HTTP 201), persisted and
  returned `triage.status: "completed"` with all nine validated fields, and the detail page
  rendered it (incident `25a3a919-7ee4-4c43-a12c-96415a8c9881`). This was a manual integration
  check, not a CI test, and is not accuracy or evaluation evidence.

Gaps and planned improvements:

- No end-to-end browser tests (Playwright/Cypress), no accessibility automation (e.g. axe) and no
  visual regression tests. Web/API integration is verified with HTTP smoke checks and component
  tests that stub fetch.
- No coverage measurement or thresholds.
- No generated contract tests between frontend runtime parsers and backend Pydantic models; the
  shapes are covered independently and must be kept aligned manually. The notebook endpoint cell
  in the runbook was checked manually against `QwenModelProvider` with a stub model, not in CI.
- No performance, soak, fuzz, outage-injection or security scanning tests; temporary-tunnel expiry
  and endpoint outage behaviour are covered by transport-mocked provider tests, not live chaos
  tests.
- The offline evaluation harness is implemented and tested with synthetic fixtures; no scored
  real-model prediction set or model metrics exist yet. The single 2026-12-18 verified incident is
  not an evaluation dataset (see [EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md)).
- Tenant-isolation tests currently cover the temporary server-owned local workspace identity (HTTP
  override and live MongoDB repository tests). Customer OIDC/RBAC object-level isolation tests are
  mandatory before customer deployment (ADR-0007).
- ML tests cover the pipeline and evaluation-harness logic with synthetic fixtures; human review
  of flagged records, taxonomy approval and model evaluation remain future work.
