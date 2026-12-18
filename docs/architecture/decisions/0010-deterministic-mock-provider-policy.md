# ADR-0010: Deterministic synthetic mock-provider policy (dev-only, opt-in, never evaluation evidence)

- **Status:** Accepted (implemented for local development; opt-in and rejected in production)
- **Date:** 2026-12-17
- **Deciders:** Founding engineering team
- **Amends:** [ADR-0006](0006-model-integration-boundary.md) and
  [ADR-0009](0009-incident-workspace-local-tenant-and-model-boundary.md) (bounded exception to the
  blanket prohibition on mock output; the unavailable default and no-fallback rules remain in force)

> **Implementation note (Phase 2):** `MockModelProvider` is implemented in
> `apps/api/src/integrai_api/providers/mock.py` and selected by `create_model_provider` in
> `providers/factory.py` only when `INTEGRAI_MODEL_PROVIDER=mock`; the default remains
> `unavailable`, and `mock` is rejected when `INTEGRAI_ENVIRONMENT=production`. Provider/model
> identifiers are `mock` and `mock-incident-triage-v1`, with `synthetic: true`. The decision text
> below records the original policy context.
>
> **Verification note (2026-12-18):** a real temporary Kaggle-hosted Qwen inference path was
> subsequently verified end-to-end for one incident under ADR-0011. This does not change the mock
> policy: the mock provider remains dev-only, opt-in, clearly labelled synthetic, rejected in
> production, never evaluation evidence and never a fallback when real inference fails.

## Context

The incident workspace renders a structured triage panel, but no trained model or verified
inference endpoint exists. Demonstrating and testing the completed-triage UI and workflow locally
currently requires injecting test providers, and the team needs a documented, safe way to exercise
that path without consuming Adaption Labs credits or pretending real inference exists.

ADR-0006 and ADR-0009 prohibit mock or canned triage output because unlabelled fake output risks
being mistaken for model capability or contaminating evaluation claims. That concern remains
valid; this ADR defines the narrow conditions under which deterministic synthetic output may be
produced during local development only.

## Decision

A `MockModelProvider` implementing the existing `ModelProvider` boundary may be added in a later
phase under the following policy. **This ADR does not implement it**, and Phase 1 only adds the
`synthetic` metadata fields and contract alignment needed to label such a provider if it is added.

- **Explicitly opt-in only.** The mock provider is never registered or selected by default.
  Enabling it requires an explicit, documented development configuration flag. It must be rejected
  when the application environment is `production`. `UnavailableModelProvider` remains the default
  provider in all environments, including local development.
- **Development and test use only.** It may be used to exercise the incident workspace and API
  contract locally. It is not a product capability and must never be enabled in production
  deployments, shared environments or customer-facing instances.
- **Clearly labelled synthetic.** The provider reports `synthetic: true` through
  `ModelProviderInfo`, `ModelStatusResponse` and every `TriageState` it produces (propagated by
  `IncidentService`). Its provider and model identifiers must be distinct from any real provider
  or trained model so stored records cannot be confused with real inference.
- **Deterministic and self-contained.** For a given `TriageRequest` the provider must return the
  same schema-valid `TriageResult` every time, derived only from deterministic fixed rules or
  templates. It must not use randomness, clocks, network calls, external AI services, Adaption
  Labs credits or any model weights. Its content must not present invented observations as real
  log evidence.
- **Never a fallback.** If a real provider is configured and is unavailable, raises or returns an
  invalid result, the incident records `unavailable` or `failed` with no result. The service must
  never route to the mock provider because real inference failed or is unconfigured.
- **Never evaluation evidence.** Mock-provider output must never be written into evaluation
  datasets, prediction files, evaluation reports, benchmarks, quality metrics or capability
  claims. The evaluation harness only scores real model predictions; synthetic mock output is
  excluded regardless of schema validity.
- **No new dependencies.** The mock provider must not require an LLM SDK, network client or any
  additional dependency.

The runtime `TriageResult` contract is now aligned with the nine-field `IncidentTriage` schema
(`incident_category`, `severity`, `summary`, `probable_root_causes`, `diagnostic_steps`,
`recommended_actions`, `missing_information`, `escalation_required`, `uncertainty_notes`, with
non-empty list constraints) so any future provider, mock or real, produces the same shape.

## Consequences

- Local development can later demonstrate the full completed-triage UI and API flow without
  credits, inference infrastructure or fabricated capability claims, provided it is explicitly
  enabled and visibly labelled synthetic.
- Stored incidents and model-status responses carry explicit `synthetic` metadata, and legacy
  documents without the field default to `synthetic: false`.
- Risk of synthetic output being mistaken for real analysis is reduced by opt-in configuration,
  production rejection, distinct identifiers, explicit labels, and exclusion from evaluation.
- Default behaviour is unchanged: `UnavailableModelProvider` remains wired, and incidents store
  `unavailable` triage states unless a real provider is configured.
- The actual `MockModelProvider` implementation, opt-in setting name and deterministic content
  remain deferred to an approved Phase 2; the frontend is unchanged in Phase 1.

## Alternatives considered

- **Hard-code triage fixtures in the frontend:** bypasses the model boundary and risks shipping
  fake output in the product UI; rejected.
- **Allow mock output as a fallback when real inference fails:** hides real failures and confuses
  operational state with demonstrated capability; rejected.
- **Enable mock automatically in local development:** too easy to mistake for real behaviour in
  shared screenshots, demos or environments; rejected in favour of explicit opt-in.
- **Integrate a generic external LLM for development:** prohibited by ADR-0006 and the brief;
  rejected.

## Open questions

- Concrete opt-in setting name, deterministic template content and validation tests (Phase 2).
- Whether and how the web UI surfaces the synthetic label visually (frontend status work is
  deferred beyond Phase 1).
