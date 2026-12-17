# ADR-0008: Local container topology with Docker Compose, health checks and localhost bindings

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

Phase 1 needs a reproducible local environment that runs MongoDB, the FastAPI API and the Next.js
web app together, with realistic security posture, clear startup ordering and no production cloud
deployment. Developers may already run a local MongoDB on port 27017.

## Decision

- One `docker-compose.yml` with three services: `mongo` (`mongo:8.0`), `api` (built from
  `apps/api`), `web` (built from `apps/web`), project name `integrai`.
- Named volume `mongo_data` persists the database; `infra/mongo/init.js` initialises the
  least-privilege application user on first volume creation.
- Health checks: `mongosh` root ping for MongoDB, Python `urllib` request to `/health/ready` for the
  API, Node `fetch` to `/` for web. `depends_on` with `condition: service_healthy` orders startup.
- All host ports bind to `127.0.0.1` and are configurable (`MONGO_PORT`, `API_PORT`, `WEB_PORT`) so
  a host port conflict can be avoided without changing the committed example defaults.
- Environment comes from root `.env` (created from `.env.example`, git-ignored) with pass-through
  defaults in Compose. `NEXT_PUBLIC_API_BASE_URL` is passed as a web build argument.
- API and web images run as non-root UID/GID 1001; all services set
  `security_opt: no-new-privileges:true`.
- No source bind mounts or hot reload in Compose; local development with hot reload uses host
  tooling (`make dev-api`, `make dev-web`). Compose is for a reproducible integrated stack and
  verification.
- Compose configuration is validated in `make check` and in CI (`docker compose config --quiet`).

## Consequences

- One command brings up a verified, healthy stack; startup order prevents the web app from starting
  before the API is ready.
- Changing `NEXT_PUBLIC_API_BASE_URL` requires rebuilding the web image.
- The official MongoDB image runs as its default container user; only API and web are explicitly
  non-root. `no-new-privileges` is set on all three.
- `docker compose down -v` destroys local data; credential rotation after first initialisation is
  manual.
- Local Compose is not a production deployment blueprint (no TLS, replicas, backups or secret
  manager).

## Alternatives considered

- **Kubernetes or cloud deployment in Phase 1:** explicitly excluded by the brief.
- **Host-installed MongoDB only:** less reproducible and varies per machine; Compose keeps parity
  with the API’s container network.
- **Running the web dev server in Compose:** conflicts with the requirement for production build
  verification and a realistic standalone runtime image.
