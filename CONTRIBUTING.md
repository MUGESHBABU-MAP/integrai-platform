# Contributing to IntegrAI

Thank you for helping build IntegrAI. This repository is at the Phase 1 engineering foundation
stage: we value small, reviewable, well-tested changes and honest documentation over volume.

## Ground rules

- **Do not commit secrets or real credentials.** `.env*` files other than `*.env.example` are
  ignored. Use placeholders in examples.
- **Do not consume Adaption Labs credits** or call paid/external AI services from development,
  tests or CI. No generic LLM fallback code belongs in this repository.
- **Do not present planned work as implemented.** Documentation and UI copy must keep implemented
  capabilities, planned capabilities, known limitations and outstanding decisions separate.
- **No tenant-owned business data endpoints** until OIDC authentication and tenant-scoped RBAC are
  implemented and reviewed.
- Stay inside the repository; do not modify host tooling or unrelated files.
- Be honest about failures: do not hide skipped tests or unverified checks.

## Development setup

See [README.md](README.md#quick-start-with-docker-compose) for the Docker Compose path and the
local (non-container) path. In short:

```bash
make env       # create local .env from .env.example (never commit it)
make setup     # install backend and frontend dependencies
make up        # start mongo, api and web in Docker Compose
make check     # run all quality checks locally
```

## Workflow

1. Create a topic branch from `main` (for example `feat/incident-schema` or `fix/readiness-timeout`).
2. Make focused changes with tests and documentation updates in the same change.
3. Run the relevant checks (`make check-api`, `make check-web`, or `make check`) and the live
   MongoDB test when you touch data access.
4. Update the affected docs and ADRs. New architectural decisions need a new ADR; do not rewrite
   the history of accepted ADRs.
5. Commit using Conventional Commits and open a pull request.

## Commit messages (Conventional Commits)

Format: `<type>(<optional scope>): <summary>`

Common types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `build`, `ci`, `perf`, `style`.
Scopes are optional and use lowercase names such as `api`, `web`, `infra`, `docs`, `security`,
`model`.

Examples:

```text
feat(api): add readiness check for MongoDB
fix(web): handle malformed readiness payloads
docs(security): document planned OIDC trust boundaries
chore: establish IntegrAI repository foundation
```

Guidelines:

- Use the imperative mood and a concise summary (≤ 72 characters).
- Explain the why in the body when the change is not obvious; note breaking changes with
  `BREAKING CHANGE:`.
- Keep commits coherent; do not mix unrelated refactors with behaviour changes.

## Code standards

Follow [docs/engineering/CODING_STANDARDS.md](docs/engineering/CODING_STANDARDS.md) and
[docs/engineering/NAMING_CONVENTIONS.md](docs/engineering/NAMING_CONVENTIONS.md).

Key points:

- **Backend:** Python 3.13, Ruff (format + lint), Mypy strict on `src` and `tests`, Pydantic at
  boundaries, safe error handling, no secrets in logs.
- **Frontend:** strict TypeScript, ESLint with zero warnings, Prettier, server components by
  default and `'use client'` only where interactivity requires it, accessible markup.
- **Dependencies:** minimize them, pin exact versions and lockfiles, and justify additions in the
  pull request. Do not add an external LLM SDK or paid service client.

## Testing expectations

- New backend behaviour needs unit tests; integration tests cover HTTP and dependency behaviour.
  Tests must not require network access unless marked `integration` and gated by env configuration.
- New frontend logic and states need Vitest / React Testing Library tests; test user-visible
  behaviour, not implementation details.
- Test fixtures must not contain real credentials or tenant data.
- See [docs/engineering/TESTING_STRATEGY.md](docs/engineering/TESTING_STRATEGY.md).

## Documentation expectations

Update the relevant document when behaviour changes:

- Product scope or user-visible promises → `docs/product/PRD.md`
- System structure, flows or interfaces → `docs/architecture/HLD.md`, `LLD.md`, or a new ADR
- Security-relevant change → `docs/security/THREAT_MODEL.md` and `SECURITY.md` if policy changes
- Model boundary or evaluation → `docs/model/EVALUATION_PLAN.md` and ADR-0006
- Tooling, conventions or test approach → `docs/engineering/`

Documentation must state whether something is implemented, planned, a known limitation or an open
decision.

## Pull request checklist

- [ ] Scope is focused and linked to an issue or milestone.
- [ ] Tests added/updated and relevant checks run successfully (list them in the PR).
- [ ] Formatting, linting, type checks and production build pass.
- [ ] No secrets, real credentials or tenant data added.
- [ ] No unsanctioned live AI inference, paid API usage or fake AI output introduced (only the
      explicit ADR-0011 opt-in path; automated tests never call a live model).
- [ ] Docs/ADRs updated; implemented vs. planned status is accurate.
- [ ] Security implications considered; new endpoints have an explicit auth/tenant story or are
      documented as not yet protected and not exposed.

## Reporting security issues

Do not open a public issue for vulnerabilities. Follow [SECURITY.md](SECURITY.md).
