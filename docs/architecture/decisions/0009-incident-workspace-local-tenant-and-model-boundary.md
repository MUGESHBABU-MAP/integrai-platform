# ADR-0009: Incident workspace with a temporary local tenant and an unavailable-by-default model provider

- **Status:** Accepted (implemented for the local incident-workspace milestone)
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team
- **Amends:** [ADR-0006](0006-model-integration-boundary.md) (design now partially implemented)
  and [ADR-0007](0007-tenant-isolation-auth-and-rbac.md) (temporary local pre-auth workspace
  exception)
- **Amended by:** [ADR-0010](0010-deterministic-mock-provider-policy.md) — a deterministic,
  synthetic, opt-in, dev-only `MockModelProvider` is implemented (Phase 2), clearly labelled
  `synthetic: true`, rejected in production, never used as evaluation evidence and never used as
  a fallback. The runtime `TriageResult` is aligned with all nine `IncidentTriage` fields, and
  `TriageState`/`ModelProviderInfo`/`ModelStatusResponse` carry explicit `synthetic` metadata.
- **Amended by:** [ADR-0011](0011-temporary-kaggle-hosting-and-strict-model-response.md) — adds an
  explicitly opt-in temporary Kaggle-hosted `QwenModelProvider` behind the same boundary with
  live `/health` probing, strict response/metadata validation and no fallback; it remains
  unavailable by default, is not a production SLA endpoint, and was verified end-to-end for one
  incident on 2026-12-18 through a temporary authenticated HTTPS Pinggy tunnel (production
  availability and accuracy remain unverified). `ModelProvider` now also exposes `status()` and
  `aclose()`.

## Context

The incident-workspace milestone explicitly authorises incident submission, storage, listing and
detail views in the Next.js and FastAPI applications before OIDC authentication, RBAC and audit
logging exist. ADR-0007 prohibits tenant-owned business-data endpoints until those controls are in
place, and requires every tenant-owned document to carry `tenant_id` with tenant-filtered
repositories and tenant-leading indexes. ADR-0006 requires all model access to go through one
internal boundary that stays unavailable and never fabricates output while no verified endpoint
exists.

The team needs to demonstrate and test the incident workflow locally without pretending that
authentication or model inference exists.

## Decision

### Temporary local workspace tenant

- The API exposes `/api/v1/incidents` (`POST`, `GET`, `GET /{incident_id}`) with a **server-owned**
  workspace identity configured by `INTEGRAI_LOCAL_TENANT_ID` (default `local-dev`, pattern
  `^[a-z0-9][a-z0-9_-]{0,63}$`). The client never supplies `tenant_id`, `status`, timestamps or
  `triage`; unknown request fields are rejected with 422.
- Every stored incident document carries `tenant_id` assigned by the server. The repository always
  filters by `tenant_id`, and both indexes lead with `tenant_id` (`tenant_created_at`,
  `tenant_incident_id`). Requests for another workspace identity receive 404 for details and an
  empty list for listing.
- This is a **temporary pre-authentication exception for local development only**. It is not
  authentication, authorisation or customer tenant isolation. The Compose stack keeps API, web
  and MongoDB bound to `127.0.0.1`, and README/UI copy states the limitation.
- ADR-0007 remains the binding gate for any customer, shared-host or multi-tenant deployment: OIDC
  token validation, server-side RBAC, audit logging for sensitive access, approved role matrix and
  cross-tenant isolation tests must exist before the incident endpoints (or any tenant-owned
  endpoint) are deployed beyond the local single-workspace setup. A future ADR must record the
  identity provider, role model and migration of the local workspace identity to validated claims.

### Model-provider boundary

- The backend implements the `ModelProvider` protocol in
  `apps/api/src/integrai_api/providers/model.py` with typed `TriageRequest`, `TriageResult` and
  `ModelProviderInfo` contracts. Services and routes depend only on this boundary; no other module
  may call a model endpoint directly.
- `UnavailableModelProvider` is the default and only wired provider. It reports
  `available: false`, `provider: "unavailable"`, `model: null` and raises
  `ModelUnavailableError` if triage is requested. `GET /api/v1/model/status` exposes this state.
- Creating an incident persists the record with `triage.status = "unavailable"` and
  `triage.result = null` when the provider is unavailable. If a configured provider becomes
  unavailable or raises during triage, the incident is still stored with `status = "failed"` (or
  `"unavailable"` for `ModelUnavailableError`), a safe reason and no result. Only a completed
  provider call may persist `triage.status = "completed"` with a structured result and model
  identifier; schema and runtime validation enforce that result/state consistency. Provider error
  details are logged without sensitive payloads and are never echoed to clients.
- The result shape currently mirrors the structured triage fields displayed in the workspace:
  `probable_root_causes` (each with `cause`, `evidence`, `confidence`), `diagnostic_steps`,
  `recommended_actions`, `missing_information` and `uncertainty_notes`. It is a subset of the
  dataset `IncidentTriage` schema; aligning the remaining fields is part of the future integration
  milestone.
- This ADR does not approve any live provider. ADR-0006's requirements remain in force: no generic
  external LLM fallback, no synthetic/cached output, no Adaption Labs calls or credit consumption
  in development/tests/CI, and no live endpoint without approved evaluation thresholds,
  recorded-fixture/replay tests, explicit opt-in configuration, credit-budget guards, timeouts,
  egress restrictions and audit logging.

## Consequences

- The incident workflow is usable and testable locally with honest "triage unavailable" states and
  no fabricated AI output.
- Tenant-scoping mechanics (schema field, repository filter, indexes, isolation tests) exist from
  the first schema, reducing migration work for the identity milestone.
- Risk: exposing the API beyond localhost before OIDC/RBAC would allow anyone to read or write the
  single workspace's incidents. This is accepted only for local development and must be blocked by
  deployment review and the ADR-0007 gate.
- No model quality or availability is claimed; `/api/v1/model/status` and each incident's triage
  state report unavailability explicitly.

## Alternatives considered

- **Wait for OIDC/RBAC before building incident workflows:** safe but blocks the explicitly
  authorised milestone; rejected.
- **Accept a tenant ID from the client or a header:** directly violates ADR-0007's ownership rule
  and invites cross-tenant mistakes; rejected.
- **Return mock or canned triage for UI development:** violates ADR-0006 and the product's
  evidence discipline; rejected.
- **Wire a generic LLM or call Adaption Labs now:** prohibited by the constraints and would blur
  evaluation/safety claims; rejected.

## Open questions

- Identity provider, role/permission matrix and how the local workspace identity migrates to
  validated principal claims (ADR-0007 open questions).
- Concrete provider adapter shape, endpoint contract and result-schema alignment once a trained
  model and verified endpoint exist (ADR-0006 open questions and `docs/model/EVALUATION_PLAN.md`).
