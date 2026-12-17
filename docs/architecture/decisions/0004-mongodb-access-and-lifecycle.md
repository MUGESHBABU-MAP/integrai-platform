# ADR-0004: MongoDB access via async PyMongo with application-owned lifecycle and least-privilege local user

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

MongoDB is the approved datastore. Phase 1 needs verified connectivity, clean lifecycle management
and safe local credentials without introducing a data model or exposing business data endpoints.
The API is async (FastAPI), so blocking drivers in request paths would be inappropriate.

## Decision

- Use PyMongo 4.20.3’s `AsyncMongoClient` wrapped in `MongoManager`, created during FastAPI lifespan
  startup and closed on shutdown. The manager owns timeouts, `appname`, `tz_aware=True`, the
  database handle, and a `ping()` health probe.
- No ODM or repository layer yet; no collections or indexes are created in Phase 1.
- Readiness (`GET /health/ready`) pings MongoDB via the admin command and returns 503 when it fails.
- Local Compose runs official `mongo:8.0` with authentication enabled, a root user used only by the
  container health check, and an `integrai_app` user created by `infra/mongo/init.js` with the
  single role `readWrite` on the application database.
- Credentials and URI come from validated environment settings (`INTEGRAI_MONGODB_URI` as
  `SecretStr`); Compose constructs the URI from root `.env` values.
- Future tenant-owned collections will carry `tenant_id`, with compound indexes leading with
  `tenant_id`, accessed only through tenant-scoped repositories (ADR-0007).

## Consequences

- Verified, testable connectivity with minimal dependencies and no blocking I/O in async paths.
- The init script runs only on first volume initialisation; credential rotation is manual and
  documented as a limitation.
- `ping` proves reachability and authentication but not collection-level permissions; the live
  integration test asserts the database handle name.
- No backup/retention/encryption-at-rest configuration exists for local Compose; production will
  use a managed MongoDB service with its own security controls.

## Alternatives considered

- **Motor or Beanie:** Motor is deprecated in the PyMongo 4.x line; Beanie adds ODM assumptions before
  the data model is designed.
- **MongoDB unauthenticated locally:** simpler, but conflicts with least-privilege principles and
  would not resemble production.
- **Connecting at import time:** obscures lifecycle and complicates tests and failure handling.
