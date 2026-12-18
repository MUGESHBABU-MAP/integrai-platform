# Architecture Decision Records

This folder records significant architecture decisions for IntegrAI. Each ADR states the context,
the decision, its consequences and the status. Accepted ADRs are not rewritten; a later ADR may
supersede one.

## Index

| ADR | Title | Status | Date |
| --- | ----- | ------ | ---- |
| [ADR-0001](0001-monorepo-structure.md) | Monorepo with independently managed web and API applications | Accepted | 2026-12-17 |
| [ADR-0002](0002-web-stack-and-runtime.md) | Web stack: Next.js App Router, strict TypeScript, Tailwind CSS, Node 20.19 runtime | Accepted (Node 24 upgrade pending) | 2026-12-17 |
| [ADR-0003](0003-api-framework-and-layering.md) | API stack: FastAPI application factory with layered modules and Pydantic Settings | Accepted | 2026-12-17 |
| [ADR-0004](0004-mongodb-access-and-lifecycle.md) | MongoDB access via async PyMongo with application-owned lifecycle and least-privilege local user | Accepted | 2026-12-17 |
| [ADR-0005](0005-structured-logging-and-errors.md) | Structured JSON logging, request correlation and a central error envelope | Accepted | 2026-12-17 |
| [ADR-0006](0006-model-integration-boundary.md) | Model integration boundary: disabled by default, no generic LLM fallback, no synthetic output | Accepted (amended by ADR-0009, ADR-0010 and ADR-0011; boundary implemented, temporary Qwen integration verified for one incident on 2026-12-18) | 2026-12-17 |
| [ADR-0007](0007-tenant-isolation-auth-and-rbac.md) | Tenant isolation and OIDC/RBAC as a gate before tenant-owned endpoints | Accepted (design only; local-only exception in ADR-0009) | 2026-12-17 |
| [ADR-0008](0008-local-container-topology.md) | Local container topology with Docker Compose, health checks and localhost bindings | Accepted | 2026-12-17 |
| [ADR-0009](0009-incident-workspace-local-tenant-and-model-boundary.md) | Incident workspace with a temporary local tenant and an unavailable-by-default model provider | Accepted (implemented for local incident milestone; amended by ADR-0010 and ADR-0011) | 2026-12-17 |
| [ADR-0010](0010-deterministic-mock-provider-policy.md) | Deterministic synthetic mock-provider policy: dev-only, opt-in, clearly labelled, never evaluation evidence or fallback | Accepted (implemented for local development; rejected in production) | 2026-12-17 |
| [ADR-0011](0011-temporary-kaggle-hosting-and-strict-model-response.md) | Temporary Kaggle Qwen hosting and strict model-response contract | Accepted (live end-to-end verified for one incident on 2026-12-18; temporary hosting, no production SLA) | 2026-12-18 |

## Status values

- **Proposed** — under discussion, not binding.
- **Accepted** — current decision; implemented unless the ADR explicitly says “design only”.
- **Superseded** — replaced by a newer ADR (link it).
- **Deprecated** — no longer relevant but kept for history.

## Template

```markdown
# ADR-NNNN: Title

- Status: Proposed | Accepted | Superseded by ADR-NNNN | Deprecated
- Date: YYYY-MM-DD
- Deciders: ...

## Context
What problem or constraint requires a decision?

## Decision
What we decided, stated precisely (implemented vs. planned).

## Consequences
Positive, negative and follow-up implications.

## Alternatives considered
Options rejected and why.

## Open questions (if any)
```

## Adding a new ADR

1. Copy the template into `NNNN-short-kebab-title.md` using the next number.
2. Record the decision and its status honestly; do not mark planned controls as implemented.
3. Add a row to the index above and link the ADR from affected documents.
