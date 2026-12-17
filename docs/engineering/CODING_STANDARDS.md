# Coding Standards — IntegrAI

These standards apply to everything in the repository. They favour clarity, strict typing, safe
defaults and minimal dependencies over cleverness. Read them with
[NAMING_CONVENTIONS.md](NAMING_CONVENTIONS.md) and
[TESTING_STRATEGY.md](TESTING_STRATEGY.md).

## 1. General principles

- Keep changes small, focused and reviewable; avoid unrelated refactoring in the same change.
- Separate concerns: HTTP transport, configuration/cross-cutting concerns, infrastructure adapters,
  domain/business logic and API schemas do not mix.
- Validate at system boundaries (environment, request payloads, external responses) and trust
  validated types internally.
- Fail safe: errors must not leak internals or credentials; logs must not contain secrets or raw
  sensitive data (headers, cookies, query strings, evidence content).
- No fabricated capability: never add AI output, analytics or security claims that are not real.
- Prefer the standard library and existing dependencies before adding a new package. New
  dependencies need a reason, exact pinning and lockfile update.
- Never call external LLMs, paid APIs or Adaption Labs endpoints from development, tests or CI.

## 2. Python backend (`apps/api`)

- **Runtime:** Python 3.13, async-first FastAPI; no blocking I/O in async handlers.
- **Formatting and lint:** `uv run ruff format .` and `uv run ruff check .`. Line length 100.
  Enabled rule groups include `E`, `F`, `I`, `B`, `UP`, `SIM`, `C4`, `PTH`, `RUF`, `ASYNC`, `S`.
  Do not add blanket `noqa`s; fix causes. Test-only `assert` (S101) and placeholder credential
  warnings (S105/S106) are configured per-file/in config.
- **Typing:** `uv run mypy src tests` with `strict = true`, `warn_unused_ignores`, Pydantic plugin.
  Annotate all functions (including tests); avoid `Any`; use `object` + narrowing for unknown data.
- **Configuration:** all settings go through `Settings(BaseSettings)` in `core/config.py` with
  `INTEGRAI_` prefix, explicit constraints and `SecretStr` for credentials. Add tests for new
  validation rules.
- **API contracts:** define Pydantic request/response models under `schemas/` with `extra="forbid"`
  where practical; use `response_model` or explicit serialisation. Never return raw exception text.
- **Errors:** raise `AppError` with a safe message and `ErrorCode` for expected failures; unexpected
  exceptions are handled centrally. Do not build ad-hoc error JSON in routes.
- **Logging:** use module loggers (`integrai.api`, `integrai.access`); pass structured fields via
  `extra` with `event` and relevant identifiers. Never log secrets, headers, bodies, query strings
  or raw evidence; log paths, IDs, counts and status only.
- **Database:** obtain the client through FastAPI dependencies/lifespan; no module-level clients.
  Future tenant-owned queries must go through tenant-scoped repositories (ADR-0007).
- **Docstrings:** module docstrings and short docstrings for public functions/classes that explain
  intent or non-obvious behaviour.
- **Tests:** Pytest with strict markers/config; fixtures isolate env and logging state. Tests must
  not depend on the ambient environment, network, or real credentials. Mark live-dependency tests
  `integration` and skip them when the gated env var is absent.
- **Imports/order:** handled by Ruff (`I`). Use absolute imports from `integrai_api`.

## 3. TypeScript / React frontend (`apps/web`)

- **TypeScript:** strict mode plus `noUncheckedIndexedAccess`, `noImplicitOverride`,
  `noFallthroughCasesInSwitch`, `isolatedModules`; no `any`, no implicit unvalidated casts. Parse
  unknown data (e.g. API JSON) with explicit type guards.
- **Formatting:** Prettier configuration (single quotes, semicolons, trailing commas, width 100).
  `npm run format:check` must pass.
- **Lint:** `npm run lint` runs ESLint with `eslint-config-next` core-web-vitals and TypeScript rules
  and `--max-warnings=0`. Fix warnings rather than suppressing them; if a suppression is truly
  needed, scope it narrowly with a justification comment.
- **React/Next conventions:**
  - App Router under `src/app`; default to Server Components. Add `'use client'` only at the
    smallest interactive boundary (currently `PlatformStatus`).
  - Keep components small and typed; use props types, avoid optional booleans with unclear defaults.
  - Keep pure logic (validation, parsing, fetch helpers) in `src/lib` so it is testable without
    rendering.
  - Effects must clean up subscriptions/aborts; do not call `setState` synchronously inside an effect
    (derive state or trigger transitions from event handlers).
  - Handle loading, success and failure states explicitly; never display fabricated data.
- **Styling:** Tailwind utility classes with tokens defined in `globals.css` `@theme`; keep visual
  language consistent (ink/mist/signal palettes, rounded panels, mono labels). Respect
  `prefers-reduced-motion`. Ensure responsive layouts and visible focus styles.
- **Accessibility:** semantic landmarks (`header`, `nav`, `main`, `section`, `footer`), section
  headings linked with `aria-labelledby`, status regions with `role="status"`/`aria-live`, labelled
  controls, meaningful button text and a skip link. Tests assert accessible roles/names.
- **Environment:** only `NEXT_PUBLIC_*` values reach the browser and they must never contain
  secrets. Validate URLs before use.
- **Security headers:** configured centrally in `next.config.ts`; do not duplicate or weaken them.

## 4. Infrastructure and configuration

- Compose files and Dockerfiles are code: keep them minimal, pin base image versions, run API/web as
  non-root, keep localhost port bindings, health checks and `no-new-privileges`.
- Never bake secrets into images or commit `.env` files. Update `*.env.example` whenever a new
  setting is introduced.
- JSON response schemas are contracts; keep backend models and frontend parsers in sync when they
  change and update both test suites.

## 5. Documentation

- Write in clear, direct English. State facts; separate implemented, planned, limitations and open
  decisions.
- Keep README, PRD, HLD, LLD, ADRs, threat model and evaluation plan consistent with code changes.
- Record architectural decisions as ADRs; do not rewrite accepted ADR history.
- Code examples and commands in docs must be runnable and accurate.

## 6. Git and review

- Conventional Commits (see CONTRIBUTING.md), focused commits, no generated artefacts or env files.
- Every PR lists the checks actually run; failing/skipped checks are reported honestly.
- Reviewers check security implications, test coverage of new behaviour, doc accuracy and the
  prohibited-capability list (no fake AI, no generic LLM, no premature tenant endpoints).
