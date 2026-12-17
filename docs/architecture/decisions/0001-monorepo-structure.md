# ADR-0001: Monorepo with independently managed web and API applications

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

IntegrAI needs a frontend and backend that can evolve and be deployed independently, while a small
founding team benefits from one repository, one issue/PR workflow and shared documentation.
Over-abstracting early (shared packages, service splits) would slow delivery and add versioning
overhead.

## Decision

Use a single Git repository with two applications under `apps/`:

- `apps/web` — Next.js/TypeScript application with its own `package.json` and lockfile.
- `apps/api` — Python package with its own `pyproject.toml` and `uv.lock`.

Each app has its own Dockerfile, tests, environment example and lint/type configuration. Shared
behaviour is expressed through documented HTTP contracts, not a speculative shared library. Docs
live under `docs/` by topic, and cross-cutting tooling lives at the repository root (`Makefile`,
`docker-compose.yml`, `.github/workflows/`).

## Consequences

- Simple onboarding and atomic changes spanning API, web and docs.
- Independent dependency management and container builds; no cross-language build tooling needed.
- No code sharing between apps yet; if shared generated API types become valuable, a future ADR can
  introduce them deliberately.
- CI runs separate backend, frontend and Compose jobs so failures are isolated.

## Alternatives considered

- **Polyrepo:** cleaner ownership boundaries but heavier coordination for a small team; rejected for
  Phase 1.
- **Monorepo with shared packages from day one:** unnecessary abstraction with no shared runtime code
  yet; deferred.
- **Backend serving the frontend:** conflicts with independent deployment and Next.js capabilities.

## Open questions

- Whether to introduce generated API client types once tenant endpoints exist.
