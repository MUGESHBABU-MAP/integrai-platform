# Product Requirements Document — IntegrAI

- **Status:** Phase 1 (engineering foundation) implemented; product capabilities planned.
- **Owner:** Founding engineering team.
- **Last updated:** 2026-12-17.

This PRD describes what IntegrAI is intended to become and precisely what the Phase 1 milestone
delivers. Nothing in the “Planned capabilities” section is available in the product today.

## 1. Product vision

IntegrAI is an enterprise technical incident intelligence platform. When systems fail, responders
face scattered logs, incomplete context and time pressure. IntegrAI is being built to help teams:

- understand technical failures;
- analyse infrastructure and application logs;
- classify incidents and assess severity;
- identify probable root causes;
- recommend safe diagnostic steps;
- recognise uncertainty and missing evidence;
- produce structured incident reports.

The long-term vision includes B2B multi-tenancy first, with a simplified B2C experience explored
later. IntegrAI's specialised model was fine-tuned externally with Adaption Labs; dataset
engineering is complete for 991 validated examples, and one temporary end-to-end inference run was
verified on 2026-12-18. No production inference service, evaluated accuracy or quality result
exists yet.

## 2. Target customers

| Segment                              | Primary need                                                          |
| ------------------------------------ | --------------------------------------------------------------------- |
| Enterprise IT operations teams       | Faster, defensible triage of service and infrastructure incidents    |
| DevOps and SRE teams                 | Evidence-grounded hypotheses and safe next diagnostic steps           |
| Software development teams           | Clearer propagation of production failures into engineering context   |
| SAP and enterprise integration teams | Understanding failures across integration landscapes and logs         |
| Managed service providers            | Consistent, repeatable incident intelligence across customer tenants  |

## 3. Problem and value proposition

Incident response today depends heavily on individual expertise under time pressure. Existing
observability tools surface signals but rarely produce a careful, evidence-linked explanation of
what probably happened, what is uncertain and which diagnostic step is safe to try next.
Generic AI assistants are not acceptable for this domain without explicit uncertainty and grounding.

IntegrAI’s value proposition:

1. **Evidence discipline** — conclusions are tied to observed logs and data; missing evidence is
   named, not guessed.
2. **Explicit uncertainty** — inference is separated from fact and carries calibrated confidence.
3. **Safety** — diagnostic recommendations are treated as high-risk output and never executed
   automatically.
4. **Defensible records** — structured incident reports that teams can review, share and audit.
5. **Enterprise readiness** — tenant isolation, least privilege and auditable behaviour by design.

These are product commitments and design goals, not claims that the current build delivers them.

## 4. Intended capabilities (planned)

| # | Capability                               | Intended user outcome                                                                 | Status                |
| - | ---------------------------------------- | ------------------------------------------------------------------------------------- | --------------------- |
| 1 | Evidence and log intake                  | Bring infrastructure and application logs into one incident view with a timeline     | Planned               |
| 2 | Incident classification                  | Identify incident type consistently                                                    | Planned               |
| 3 | Severity assessment                      | Assess severity with explainable criteria                                             | Planned               |
| 4 | Probable root-cause hypotheses           | Surface candidate causes with supporting evidence and competing hypotheses            | Planned               |
| 5 | Uncertainty and missing-evidence signals | Make confidence, gaps and assumptions explicit                                        | Planned               |
| 6 | Safe diagnostic recommendations          | Suggest constrained, reviewed next diagnostic steps; never execute them automatically | Planned               |
| 7 | Structured incident reports              | Produce reviewable records of evidence, hypotheses, gaps and recommendations          | Planned               |
| 8 | Multi-tenant workspace administration    | Separate tenant data and access via OIDC and tenant-scoped RBAC                       | Planned (design only) |

## 5. Phase 1 scope — engineering foundation

### 5.1 In scope (implemented in this milestone)

- Monorepo with independently managed `apps/web` (Next.js) and `apps/api` (FastAPI).
- Production-oriented backend foundation: validated environment settings, application factory,
  MongoDB client lifecycle, connection validation, structured JSON logging, request ID middleware,
  centralised exception handling with one error envelope, liveness and readiness endpoints.
- Professional responsive landing page that introduces IntegrAI, shows the configured model
  provider's live status (unavailable by default), labels planned capabilities, and shows a live
  backend connectivity indicator with loading, success and failure states.
- Docker Compose local stack (MongoDB, API, web) with health checks, persistent volume,
  environment-based configuration, localhost-only port binding, non-root API/web containers and
  least-privilege MongoDB application user.
- Automated backend unit/integration tests, frontend component tests, type checking, linting,
  formatting and production build verification.
- GitHub Actions CI configuration.
- Governance and design documentation: README, CONTRIBUTING, SECURITY, this PRD, HLD, LLD, ADRs,
  threat model, evaluation plan, coding standards, naming conventions and testing strategy.

### 5.2 Explicitly out of scope (not implemented)

- Incident management workflows and incident data models.
- Log/evidence ingestion pipelines and any tenant-owned business data endpoints.
- AI inference, model training, fine-tuning, dataset generation tooling and evaluation runs.
- Fake or simulated AI responses, or integration of a generic external LLM as a substitute.
- Authentication provider integration, authorisation enforcement and user management.
- Billing, subscription management, pricing and metering.
- Production cloud deployment, TLS, gateways, observability backends and autoscaling.
- Unnecessary microservices or speculative shared packages.

## 6. Phase 1 acceptance criteria and outcome

| Criterion                                         | Target                                                        |
| ------------------------------------------------- | ------------------------------------------------------------- |
| Repository structure and governance docs         | Present and consistent with implementation                   |
| Backend starts and serves health                  | `/health/live` 200, `/health/ready` 200 with live MongoDB    |
| MongoDB connectivity verified                     | Readiness ping and live integration test against Compose     |
| Frontend starts and communicates with backend     | Landing page loads; status card reflects readiness endpoint   |
| Quality gates                                     | Tests, type checks, lint, formatting, production build pass    |
| Compose configuration                             | `docker compose config --quiet` passes; stack runs healthy    |
| Security hygiene                                  | No secrets committed; `.env` ignored; safe errors/logs        |
| Git                                               | Local commit on `main`; clean working tree; no remote/push    |

The verification results actually observed at completion are reported alongside this milestone
delivery rather than recorded here as permanent claims.

## 7. Users and key journeys (future)

**Primary persona — Incident responder (SRE/DevOps):** receives an alert, opens an incident
workspace, adds logs and context, reviews the evidence timeline, sees candidate causes with
confidence and gaps, and accepts only diagnostic steps that are safe and relevant.

**Secondary persona — Engineering lead / incident manager:** reviews the structured incident report,
checks which conclusions are supported by evidence and what remains unknown, and shares it with
stakeholders.

**Buyer persona — Enterprise platform owner:** evaluates tenant isolation, access control, data
handling and auditability before onboarding teams or customers.

None of these journeys are functional in Phase 1.

## 8. Product principles

1. **Evidence over fluency.** Outputs distinguish observed evidence, inference and missing data.
2. **Uncertainty is a feature.** Abstention or lowering confidence is correct when evidence is
   insufficient; fabricated certainty is a defect.
3. **Safety first for recommendations.** Diagnostic suggestions are advisory only and must pass a
   safety rubric before release.
4. **Tenant isolation by design.** Tenant-owned records carry a tenant identifier; access runs
   through tenant-scoped repositories; no business endpoints before auth and RBAC exist.
5. **Honest product surface.** The interface never displays fabricated analytics, outputs or
   customer statistics.
6. **Operable from day one.** Structured logs, request correlation, health checks and safe error
   responses are foundation requirements.
7. **Minimal dependency surface.** Prefer standard library and small, well-maintained packages.

## 9. Success metrics

**Phase 1 (engineering):** all acceptance criteria above verified locally; a new engineer can bring
up the stack and run all checks from the README.

**Future product metrics (not yet instrumented; definitions are open decisions):**

- Incident triage time reduction compared with baseline workflows.
- Classification/severity agreement with expert reviewers.
- Root-cause hypothesis usefulness as rated by responders.
- Calibration of confidence and appropriate abstention on insufficient evidence.
- Safety-pass rate of recommended diagnostic steps.
- Evidence-grounding ratio of claims in generated reports.

No baseline values or target numbers are claimed or invented. Thresholds for model release are
outstanding decisions in [EVALUATION_PLAN.md](../model/EVALUATION_PLAN.md).

## 10. Assumptions, risks and mitigations

| Assumption or risk                                                       | Impact                         | Current mitigation / plan                                      |
| ------------------------------------------------------------------------ | ------------------------------ | -------------------------------------------------------------- |
| Specialised model is not hosted as a production service                       | Core capability limited to temporary hosting | Model boundary implemented; temporary Kaggle integration verified for one incident; production hosting and evaluation pending |
| Adaption Labs credits are limited                                        | Cost of careless development   | No calls in dev/tests/CI; credit budget guard planned          |
| Incident and log data is highly sensitive                                | Security and trust risk        | No data endpoints yet; tenant isolation, redaction and retention planned before ingestion |
| Incomplete evidence can produce wrong root causes                        | Dangerous recommendations      | Explicit uncertainty, abstention, safety rubric, human review  |
| Scope creep into AI features during foundation                          | Unverified product claims      | Phase 1 exclusions enforced in code review and docs            |
| Node 24 unavailable in initial environment                               | Runtime drift                  | Documented limitation; pinned Node 20.19; upgrade follow-up    |

## 11. Outstanding product decisions

1. **Incident taxonomy:** incident classes and subclasses, and whether customers can extend them.
2. **Severity model:** criteria/scale and how customer-specific policies are accommodated.
3. **Structured report schema:** required fields, citation/evidence format, export formats.
4. **Evidence sources:** which log formats and integrations are supported first (SAP, cloud,
   Kubernetes, application logs) and whether ingestion is push or pull.
5. **Data retention and deletion:** retention windows, tenant deletion SLAs, redaction defaults.
6. **Model release thresholds:** calibration, abstention and safety thresholds for launch.
7. **Deployment and tenancy model:** single multi-tenant deployment vs. dedicated tiers; B2C
   sequencing after B2B.
8. **Auth provider and RBAC roles:** IdP compatibility, role matrix, workspace/tenant granularity.
9. **Pricing and billing model:** excluded from Phase 1 and undecided.
10. **Compliance targets:** which certifications or data-residency commitments to pursue.

## 12. Future milestone outline (indicative, not committed)

1. **Phase 2 — Identity, tenancy and incident core:** OIDC integration, tenant-scoped RBAC,
   tenant-isolated repositories, incident/evidence data model, audit logging, ingestion for a
   narrow log slice.
2. **Phase 3 — Model integration and evaluation:** verified Adaption Labs endpoint behind the model
   boundary, evaluation harness, safety rubric, calibrated uncertainty, credit controls.
3. **Phase 4 — Workflow and reporting:** structured report lifecycle, collaboration, exports,
   diagnostic-step review flow.
4. **Phase 5 — Hardening and launch:** CSP, rate limiting, scanning, observability backend,
   deployment infrastructure, billing if approved.

Each phase requires its own requirements and design review.
