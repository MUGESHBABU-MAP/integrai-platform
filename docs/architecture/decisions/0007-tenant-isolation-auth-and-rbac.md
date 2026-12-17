# ADR-0007: Tenant isolation and OIDC/RBAC as a gate before tenant-owned endpoints

- **Status:** Accepted (design only; not implemented)
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team
- **Amendment:** [ADR-0009](0009-incident-workspace-local-tenant-and-model-boundary.md) records a
  temporary, local-development-only server-owned workspace tenant for the incident workflow. The
  ADR-0007 gating requirement remains in force for any customer or multi-tenant deployment.

## Context

IntegrAI targets B2B multi-tenancy and will process sensitive incident evidence. Phase 1 must
establish the design but must not prematurely implement authentication or expose tenant data
without the controls that protect it. The brief requires documenting planned OIDC authentication and
tenant-scoped RBAC and forbids tenant-owned business data endpoints before those controls exist.

## Decision

Phase 1 implements no authentication or authorisation and exposes only non-tenant operational
health endpoints. The following design is binding for the identity milestone:

- **Authentication:** OIDC authorisation-code flow with PKCE through a selected provider. The API
  acts as a resource server and validates access tokens (signature via JWKS, issuer, audience,
  expiry, allowed algorithms). The web session/token pattern will be chosen with the provider
  (open decision).
- **Principal context:** validated claims are mapped by a dedicated dependency into a principal
  (user ID, tenant ID, roles/permissions). Tenant and role claims from untrusted request data are
  ignored for authorisation and ownership decisions.
- **Authorisation:** tenant-scoped RBAC enforced server-side per endpoint and per resource.
  Candidate roles (`tenant_admin`, `responder`, `viewer`) and their permission matrix must be
  approved before implementation.
- **Tenant isolation:** every tenant-owned document carries `tenant_id`. Repositories require a
  tenant context and always apply the tenant filter; compound indexes lead with `tenant_id`.
  Cross-tenant access is denied by default and covered by dedicated isolation tests.
- **Gating:** no tenant-owned business data endpoint may be merged or deployed before OIDC
  validation, RBAC enforcement, tenant-scoped repositories, audit logging for sensitive access and
  isolation tests exist. Integration tests must prove cross-tenant reads/writes fail.
- **Audit and operations:** security-relevant events are logged to a separate structured audit
  stream with tenant and actor identifiers, without logging evidence content by default.

## Consequences

- Phase 1 users see only health and product information; no business data can leak because none is
  stored or served.
- Incident data modelling must include `tenant_id` and tenant-aware indexing from its first schema.
- The identity milestone carries significant design work (provider choice, role matrix, session
  pattern) before incident features can be exposed to customers.

## Alternatives considered

- **Minimal auth now (single-user API key):** would create throwaway security code and encourage
  premature data endpoints; rejected.
- **Tenant ID supplied by the client without derived claims:** unsafe and prohibited by this ADR.
- **Separate database per tenant:** stronger physical isolation but operationally heavier for the
  initial B2B stage; may be revisited for premium tiers.

## Open questions

- Identity provider and B2B SSO requirements.
- Exact role/permission matrix and workspace vs. tenant granularity.
- Whether enterprise tiers require dedicated databases or customer-managed keys.
