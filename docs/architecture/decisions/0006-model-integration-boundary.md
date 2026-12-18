# ADR-0006: Model integration boundary — disabled by default, no generic LLM fallback, no synthetic output

- **Status:** Accepted (amended by ADR-0009, ADR-0010 and ADR-0011; boundary implemented, temporary
  Kaggle Qwen integration verified for one incident on 2026-12-18; no production model service)
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team
- **Amendment:** [ADR-0009](0009-incident-workspace-local-tenant-and-model-boundary.md) records the
  first implementation of this boundary (`ModelProvider` with an unavailable default); the
  integration and live-provider requirements below remain in force.
- **Amendment:** [ADR-0011](0011-temporary-kaggle-hosting-and-strict-model-response.md) permits a
  temporary Kaggle-served fine-tuned Qwen adapter for explicit opt-in integration validation
  behind the same boundary and strict response contract; it is not a production SLA provider, is
  never a fallback to mock, and does not approve paid generic LLM services.
- **Amendment:** [ADR-0010](0010-deterministic-mock-provider-policy.md) permits a deterministic,
  synthetic, dev-only, explicitly opt-in `MockModelProvider` (implemented in Phase 2) that is
  clearly labelled `synthetic: true`, is never used as evaluation evidence and is never a
  fallback when real inference fails. Unlabelled, default or production mock output remains
  prohibited.

## Context

IntegrAI is independently developing a specialised model through Adaption Labs; dataset generation
is underway. No trained model and no verified inference endpoint exist. Hackathon credits are
limited and must not be consumed by development activity. The brief forbids inventing capabilities
or evaluation results, generating fake AI responses, or integrating a generic external LLM as a
substitute.

## Decision

- Model access will occur only through one internal boundary (working name `ModelGateway`), owned
  by the backend, with typed request and result contracts. No other module may call a model provider
  directly.
- The default implementation is an explicit “unavailable / integration pending” adapter. If no
  verified endpoint and configuration are present, model-backed features must be disabled and API
  or UI must say so. They must not return canned, cached or fabricated analyses.
- Only a verified Adaption Labs endpoint may be integrated as the primary provider. There is no
  automatic fallback to a generic external LLM or paid AI service.
- Results must be validated structured outputs carrying: findings with evidence references,
  confidence, explicit missing-evidence/assumption lists, an abstention/insufficient-evidence state,
  and model/version metadata. The boundary never executes diagnostic actions.
- Before any live integration: an evaluation plan with agreed thresholds (calibration, abstention,
  safety), recorded-fixture/replay tests, explicit opt-in configuration, credit-budget guards,
  timeouts, egress restrictions and audit logging must exist. Development, tests and CI must not
  consume Adaption Labs credits.
- UI copy states that AI model integration is pending and displays no AI outputs in Phase 1.

## Consequences

- Dataset and model work can proceed independently without contaminating product code or making
  premature promises.
- Product features that depend on the model remain unavailable until the integration milestone;
  incident core work must be designed so model-backed steps can stay disabled cleanly.
- A future ADR is required to accept a concrete provider contract, model version and evaluation
  thresholds; this ADR intentionally does not invent them.

## Alternatives considered

- **Integrate a generic LLM now behind the same interface:** prohibited by the brief; would also
  blur evaluation and safety claims.
- **Return mock/simulated analyses for UI development:** prohibited because fake output risks being
  mistaken for capability; rejected.
- **Call Adaption Labs during development to explore:** would consume limited credits without an
  agreed evaluation plan; deferred until explicit budget approval.

## Open questions

- Exact Adaption Labs endpoint contract, authentication, SLAs and rate limits.
- Model gateway deployment shape (in-process adapter vs. separate service) and caching policy.
- Concrete release thresholds and human-review requirements (see `docs/model/EVALUATION_PLAN.md`).
