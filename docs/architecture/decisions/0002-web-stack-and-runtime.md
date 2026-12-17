# ADR-0002: Web stack — Next.js App Router, strict TypeScript, Tailwind CSS, Node 20.19 runtime

- **Status:** Accepted (Node 24 upgrade pending)
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team

## Context

The brief approves Next.js, React, strict TypeScript and Tailwind CSS, and asks to reuse an
existing Node 24 environment if available without installing nvm or another version manager. On the
initial build machine Volta was absent; only Node 20.19.0 (active) and an unsupported Node 23.3.0
were present. Next.js 16 requires Node >= 20.9, Vitest 4 requires Node 20/22/24+, and jsdom 27
requires Node 20.19+ or newer. ESLint 10 was tested but `eslint-config-next@16.5.2` bundles plugins
that only declare peer support through ESLint 9.

## Decision

- Next.js 16.5.2 with the App Router, React 19.3.1 and TypeScript 5.9.3 in strict mode with
  `noUncheckedIndexedAccess`, `noImplicitOverride` and `noFallthroughCasesInSwitch`.
- Tailwind CSS 4.3.5 through `@tailwindcss/postcss`, with design tokens defined in `@theme` in
  `globals.css`.
- Server components by default; client components only where interaction is required
  (`PlatformStatus`).
- Runtime pinned to Node 20.19.0 in `.nvmrc`, `package.json` engines, and the multi-stage
  `node:20.19.0-bookworm-slim` Dockerfile; `output: 'standalone'` for a small runtime image.
- Exact dependency versions in `package.json` plus npm lockfile; npm as package manager.
- ESLint 9.39.5 with `eslint-config-next` flat config and `--max-warnings=0`; Prettier 3.10.3.
- Vitest 4.1.12 with jsdom 27 and React Testing Library 16 for tests.

## Consequences

- Everything builds and tests reliably on the available runtime today.
- Node 24 is not in use even though preferred; a future upgrade requires only bumping `.nvmrc`,
  engines, Dockerfile base images and re-running checks. `@types/node` is pinned to the 20.x line
  until then.
- npm emits a deprecation warning for ESLint 9; revisit when `eslint-config-next` supports ESLint 10.
- Build-time inlining of `NEXT_PUBLIC_API_BASE_URL` means changing the API URL requires rebuilding
  the web image.

## Alternatives considered

- **Install Node 24 via a version manager:** prohibited by the brief and would modify the host.
- **Use Homebrew Node 23:** unsupported by current Vitest/jsdom; rejected.
- **Downgrade Vitest to support older Node:** unnecessary because Node 20.19 already meets Vitest 4
  requirements.
- **ESLint 10 with forced peer overrides:** lint ran but the dependency tree reported invalid peers;
  rejected for reliability.
- **TypeScript 7:** `eslint-config-next` peer range excludes it; kept TypeScript 5.9.
