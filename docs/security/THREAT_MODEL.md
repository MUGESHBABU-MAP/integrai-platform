# Threat Model — IntegrAI

- **Status:** Phase 1 foundation reviewed; future components are modelled as planned targets.
- **Last updated:** 2026-12-17.
- **Related:** [SECURITY.md](../../SECURITY.md), [HLD.md](../architecture/HLD.md),
  [ADR-0006](../architecture/decisions/0006-model-integration-boundary.md),
  [ADR-0007](../architecture/decisions/0007-tenant-isolation-auth-and-rbac.md),
  [EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md).

## 1. Scope and approach

This threat model covers the Phase 1 codebase (web app, API, local Compose infrastructure,
repository/CI configuration) and records threats for planned components so that controls are designed
before sensitive data or model output is introduced. Each threat carries a status:

- **Implemented** — control exists in this repository and was exercised by tests or review.
- **Partial** — some mitigation exists; residual risk is stated.
- **Planned** — design only; must exist before the relevant capability ships.
- **Accepted** — known risk accepted for the local-only Phase 1 scope.

## 2. Assets

| Asset                                  | Sensitivity now                         | Sensitivity when product ships                     |
| -------------------------------------- | --------------------------------------- | -------------------------------------------------- |
| Tenant incident data and logs          | None stored                             | Critical — customer infrastructure details         |
| Model inputs/outputs (evidence, reports)| None exist                             | High — derived from incident data                  |
| Identity and access data (users, roles)| None exist                             | High                                               |
| Local/CI credentials and config        | Local placeholder credentials only      | High in any deployed environment                   |
| Service availability and integrity     | Local development                       | High                                               |
| Source code, dependencies and CI       | Repository integrity                    | High — supply-chain trust                          |
| Logs and request metadata              | Local, no sensitive fields logged       | Moderate — must stay free of secrets/evidence      |

## 3. Actors and trust boundaries

| Actor                          | Trust level | Notes                                                           |
| ------------------------------ | ----------- | --------------------------------------------------------------- |
| Unauthenticated internet user  | Untrusted   | Phase 1 exposes only health endpoints and a static landing page |
| Browser user                   | Untrusted   | Can call API within CORS rules; client code is not a trust boundary |
| Future authenticated tenant user | Untrusted until authorised | Claims must be validated; authorisation server-side |
| Future model provider          | External    | Only verified Adaption Labs endpoint; responses treated as untrusted input |
| Operator / developer           | Trusted with controls | Uses local env files and CI; least privilege expected          |
| Dependencies / container images| External supply chain | Pinned via lockfiles/images; scanning pending                  |

Trust boundaries: browser ↔ web server; browser ↔ API (CORS); API ↔ MongoDB; API ↔ future OIDC
provider; API ↔ future model endpoint; developer machine ↔ repository/CI; container ↔ host
(localhost bindings, non-root users).

## 4. Current attack surface (Phase 1)

- `GET /health/live` — unauthenticated, no dependency access.
- `GET /health/ready` — unauthenticated; triggers a MongoDB `ping`.
- `/docs`, `/openapi.json` — non-production environments only.
- All other paths return the 404 error envelope.
- Web app `/` — static landing page plus client-side request to the configured API URL.
- Local MongoDB on `127.0.0.1` with authentication; API/web ports on `127.0.0.1`.
- No tenant data endpoints, no file uploads, no model endpoints, no admin surface.

## 5. Threat analysis

### 5.1 Spoofing and identity

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| S-1 | No user authentication; anyone can call existing API routes | Accepted (limited surface) | Only health endpoints exist and expose no data. OIDC validation is a hard gate before any tenant endpoint (ADR-0007). |
| S-2 | Caller forges tenant ID or role in request payload/headers | Planned | Authorisation derives tenant and roles exclusively from validated token claims; tenant IDs in bodies never decide ownership. |
| S-3 | Token replay, wrong audience/issuer, algorithm confusion | Planned | Validate signature via JWKS, issuer, audience, expiry and algorithm allow-list; short-lived tokens; HTTPS only. |
| S-4 | Spoofed `X-Request-ID` used to confuse log correlation | Implemented | Middleware ignores inbound IDs and generates its own UUID; access/error logs and response header use the generated value. |
| S-5 | Rogue model endpoint impersonates provider | Planned | TLS verification, configured allow-listed endpoint, authenticated gateway, egress restrictions. |

### 5.2 Tampering

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| T-1 | Malicious log/evidence content changes model instructions (prompt injection) | Planned | Model boundary treats evidence as data; constrained output schema; evaluation red-team set; recommendations never auto-executed; human review. |
| T-2 | Client modifies readiness response or frontend code | Accepted | Client is untrusted; no security decision relies on frontend state. Model/business data never rendered as trusted without server enforcement. |
| T-3 | Cross-tenant write/update/delete | Planned | Tenant-scoped repositories inject `tenant_id`; object-level authorisation; compound indexes; dedicated negative tests. |
| T-4 | Supply-chain compromise of dependency or base image | Partial | Lockfiles (`uv.lock`, `package-lock.json`), exact versions, minimal dependencies, pinned tool image versions. Missing: hash/digest pinning, Dependabot/Renovate, SBOM and vulnerability scanning. |
| T-5 | Unauthorised modification of CI pipeline | Partial | `permissions: contents: read`, no secrets used in Phase 1 workflow; branch protection and reviewed CI changes planned when hosted. |

### 5.3 Repudiation

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| R-1 | Cannot correlate an action with a request | Implemented (Phase 1) | JSON access logs with generated request ID, path without query, status, duration; `X-Request-ID` surfaced to the status card. |
| R-2 | No audit trail for sensitive actions (role changes, data access, exports) | Planned | Separate structured audit log with actor, tenant, action, resource and timestamp; tamper-resistant storage and retention. |
| R-3 | Logs altered or deleted by an attacker with host access | Accepted locally / Planned | Container stdout only today. Production: centralised append-only log sink with access controls. |

### 5.4 Information disclosure

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| I-1 | Error responses leak stack traces, DB details or raw input | Implemented | Central handlers return fixed safe messages and codes; validation details exclude rejected values; unexpected exceptions return generic 500 while details go to logs with request ID. Tests cover 403/404/405/422/500. |
| I-2 | Secrets in logs or process output | Implemented (current code) | MongoDB URI is `SecretStr` and masked in repr; access logs exclude headers, cookies, query strings and bodies; `httpx`/`httpx2`/`httpcore` loggers raised to WARNING. Tests verify tokens in query/header are not logged. |
| I-3 | Secrets committed to Git | Implemented | `.gitignore` excludes `.env*` except `*.env.example`; only placeholder local values in examples; image `printenv`/history not embedded. |
| I-4 | API docs/schema exposed in production | Implemented | `environment=production` disables `/docs` and `/openapi.json`; `/redoc` always disabled. |
| I-5 | Sensitive query strings leak via access logs or referrer | Implemented (logs) / Planned (referrer policy) | Middleware logs path only. Web sends `Referrer-Policy: strict-origin-when-cross-origin`. Never put secrets in query strings. |
| I-6 | Cross-origin data access via browser | Implemented | CORS allow-list only, no credentials, `GET` only, `Content-Type` header only. Unconfigured origins receive no `Access-Control-Allow-Origin`. |
| I-7 | Clickjacking, MIME sniffing, unwanted browser features | Implemented | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`; `X-Powered-By` removed. CSP planned. |
| I-8 | Sensitive incident evidence stored/logged in plaintext or over-wide access | Planned | Field-level minimisation and redaction before storage/logging, encryption at rest via managed MongoDB, least-privilege roles, retention limits, no evidence content in default logs. |
| I-9 | Model output leaks system prompts, other tenants’ data or hidden reasoning | Planned | Per-tenant request isolation, no cross-tenant retrieval, output validation, leakage tests in evaluation; no hidden chain-of-thought exposure. |
| I-10 | Verbose health/readiness information aids reconnaissance | Accepted | Readiness exposes only `mongodb: ok/unavailable`; no versions of dependencies, hosts or credentials. |

### 5.5 Denial of service

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| D-1 | Flooding `/health/ready` triggers a MongoDB ping per request | Accepted locally / Planned | Localhost-only binding in Phase 1. Production: ingress rate limits, caching/coalescing of readiness probes, endpoint separation from public traffic. |
| D-2 | Oversized log/evidence uploads exhaust memory or storage | Planned | Ingestion size limits, streaming with bounds, quotas per tenant, backpressure and timeouts; no upload endpoints exist yet. |
| D-3 | Model endpoint latency or cost abuse drains credits/budget | Planned | Timeouts, circuit breaker, per-tenant quotas, explicit credit-budget guard and alerts; no live model calls exist. |
| D-4 | MongoDB outage cascades into API unavailability | Partial | Readiness returns 503 promptly via short timeouts (3s default); liveness stays 200. No caching/circuit breaker yet. |

### 5.6 Elevation of privilege

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| E-1 | Caller accesses another tenant’s resource by guessing IDs | Planned | Tenant filter enforced in repositories, object-level authorisation, deny-by-default tests; blocked by ADR-0007 gating. |
| E-2 | Horizontal/vertical role escalation (viewer performs admin actions) | Planned | Server-side permission checks per route and action; role changes restricted to `tenant_admin`; audited. |
| E-3 | Container escape / privilege escalation inside container | Partial | API/web run as non-root UID 1001; all services `no-new-privileges:true`; no host mounts in Compose except read-only Mongo init script. MongoDB runs as image default user without explicit non-root setting; read-only root filesystems and capability drops planned. |
| E-4 | Database user has excessive privileges | Implemented (local) | App user has `readWrite` only on the application database; root used only for container health check. Production per-service users and secret manager planned. |
| E-5 | Misconfigured CORS or debug mode enables attacks | Implemented | CORS origins validated to http(s) origins without paths/credentials; production disables docs; only `local`/`test`/`production` accepted. |

### 5.7 AI-specific and future product threats

| ID | Threat | Status | Controls / plan |
| -- | ------ | ------ | --------------- |
| A-1 | Model produces fabricated root causes or confident wrong answers | Planned | Evidence-linked outputs, calibrated confidence, abstention for missing evidence, evaluation thresholds, human review, UI marks inference vs. fact. |
| A-2 | Unsafe diagnostic recommendation harms systems | Planned | Output constrained and assessed against a safety rubric; recommendations advisory only, never auto-executed; evaluation includes unsafe-action tests. |
| A-3 | Fake/mock AI output mistaken for real capability | Implemented (prevention) | No model code or mock output exists; UI and docs state integration is pending; model row always “Pending”; evaluation document contains no invented results. |
| A-4 | Uncontrolled Adaption Labs credit consumption | Partial | No calls in dev/tests/CI; no external LLM integration. Budget guard and explicit opt-in planned before live integration. |
| A-5 | Training data contamination or leakage from customer incidents | Planned | Dataset governance, consent/licence tracking, de-identification, tenant data excluded from training without explicit agreement; evaluation set held out and access-controlled. |

## 6. Security controls — implemented vs. pending

| Control                                              | Status      |
| ---------------------------------------------------- | ----------- |
| Environment validation and secret masking            | Implemented |
| Safe error envelope and non-leaking 500s             | Implemented |
| Request IDs and JSON access logs without sensitive fields | Implemented |
| Restricted CORS                                      | Implemented |
| Localhost-only port publishing                       | Implemented |
| Non-root API/web containers, `no-new-privileges`     | Implemented |
| Least-privilege local MongoDB app user               | Implemented |
| Web security headers (excluding CSP)                 | Implemented |
| Production-disabled API docs                         | Implemented |
| Git-ignore for env files, no committed secrets       | Implemented |
| Dependency lockfiles                                 | Implemented |
| OIDC authentication                                  | Planned — not implemented |
| Tenant-scoped RBAC and tenant-isolated repositories  | Planned — not implemented |
| Tenant data endpoints                                | Blocked until the above exist |
| Rate limiting, request size limits, ingress/WAF      | Planned |
| Audit logging and centralised log retention          | Planned |
| CSP, HTTPS/TLS, HSTS                                 | Planned |
| Secret manager and credential rotation               | Planned |
| Dependency/image scanning, SBOM, digest pinning      | Planned |
| Model gateway auth, output safety, credit budget     | Planned |
| Backups, DR, incident response runbook               | Planned |

## 7. Assumptions and open decisions

- Local development uses placeholder credentials and localhost-only bindings; production controls
  are out of scope for Phase 1 and assumed to be provided by the future deployment platform.
- Security contact/channel is not yet formally designated (see SECURITY.md).
- Compliance targets (e.g. SOC 2, ISO 27001, data residency) are undecided and will materially
  affect logging, retention and vendor choices.
- OIDC provider, session pattern and role matrix are open (ADR-0007).
- Model hosting, contract and data-processing terms with Adaption Labs are open (ADR-0006).
- Whether tenant tiers need dedicated databases or customer-managed keys is open.
