# Security Policy

IntegrAI is an enterprise incident intelligence platform in its Phase 1 engineering-foundation
stage. Security is a design requirement from the start, and we want to hear about weaknesses early.

## Supported versions

| Version            | Status                      | Security support |
| ------------------ | --------------------------- | ---------------- |
| `main` (0.1.x)     | Pre-release foundation      | Best effort by the founding team |

There is no production deployment yet. The code in this repository is intended for local
development and review only.

## Reporting a vulnerability

**Please do not report security issues through public GitHub issues, discussions or pull requests.**

Use a private channel instead:

- Once this repository is hosted on GitHub, use **GitHub private vulnerability reporting**
  (Security → Report a vulnerability) for the repository, or
- Contact the repository maintainers through the organisation’s designated private security
  channel. That channel and a security alias are still to be formally designated; no public
  security email address exists yet.

Include in your report: a description of the issue and impact, steps to reproduce, affected
component (web, API, infrastructure, docs), any proof-of-concept, and how you would like to be
credited. We aim to acknowledge reports within a few business days and will agree a disclosure
timeline with you. Please give us reasonable time to remediate before public disclosure.

## Scope

In scope:

- The FastAPI backend under `apps/api` (configuration, middleware, error handling, logging,
  health endpoints, MongoDB access).
- The Next.js frontend under `apps/web` (API URL handling, rendering, headers).
- Docker Compose and MongoDB bootstrap configuration under `docker-compose.yml` and
  `infra/mongo/`.
- CI configuration and repository governance.

Out of scope in this milestone: the product has no authentication, no customer tenant data, no
cloud deployment and no production model service. The temporary, explicitly opt-in Kaggle-hosted
Qwen path is local/development integration only (verified for one incident on 2026-12-18, no
production SLA); its tunnel URL and bearer key remain local secrets and must never be committed.
Reports about missing features listed below as “planned” are still welcome as design input, but
they are known gaps rather than surprises.

## Security model — what is implemented today

- **No secrets committed.** Only `*.env.example` templates with local placeholders are tracked;
  `.env*` files are git-ignored. Local MongoDB uses placeholder credentials and is bound to
  `127.0.0.1` only.
- **Configuration validation.** The API refuses invalid environment settings at startup and stores
  the MongoDB URI as a masked `SecretStr`. CORS origins are validated (http/https origins only, no
  paths or credentials).
- **Least-privilege database user.** `infra/mongo/init.js` creates an application user with
  `readWrite` on the single application database. The root user is used only by the container
  health check.
- **Safe error responses.** Unhandled exceptions and validation errors return a consistent
  envelope that never echoes stack traces, internal exception messages or rejected raw values.
- **Safe logging.** Single-line JSON logs carry a request ID per request. Access logs include
  method, path without query string, status, duration and event name — not headers, cookies,
  query strings or request bodies. HTTP client loggers that may emit full URLs are quieted.
- **Transport surface.** CORS allows only configured origins, only `GET`, only `Content-Type`, and
  no credentials. In production, `/docs`, `/redoc` and `/openapi.json` are disabled.
- **Browser hardening.** The web app sends `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy` and
  `Cross-Origin-Resource-Policy`, and hides the `X-Powered-By` header.
- **Containers.** API and web images run as non-root UID 1001. All Compose services set
  `no-new-privileges:true` and publish ports on `127.0.0.1` only.
- **Surface minimisation.** Only liveness and readiness endpoints exist. There are no tenant-owned
  business data endpoints, no AI endpoints, no uploads and no external LLM integration.

## Security controls that are planned but NOT implemented

Do not assume these exist:

- OIDC/OAuth2 authentication and session/token validation.
- Tenant-scoped RBAC, tenant context propagation and repository-level tenant filtering.
- Tenant-owned data endpoints and their authorisation tests. **None may ship before the above.**
- Rate limiting, request-size limits, abuse protection and API gateway policies.
- Security audit logging and alerting; log shipping and retention controls.
- Secret manager / vault integration, credential rotation automation and per-environment secrets.
- TLS termination and HTTPS-only cookies/headers (handled by future deployment infrastructure).
- A full Content-Security-Policy (currently only the headers listed above are set).
- Model-serving controls: endpoint authentication, prompt/output injection defences, output
  filtering and credit-budget protection.
- Supply-chain hardening beyond lockfiles: image digest pinning, SBOM generation, dependency and
  container scanning in CI.
- Automated backups, disaster recovery and incident response runbooks.

See [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) for the full threat analysis,
including threats specific to future tenant data, log ingestion and AI model output.

## Handling sensitive incident data (future)

IntegrAI is intended to process sensitive infrastructure and application logs. Before any such
data is accepted, the project must implement and verify tenant isolation, authentication,
authorisation, retention/deletion policy, redaction strategy and secure log handling. Phase 1
stores no tenant data.
