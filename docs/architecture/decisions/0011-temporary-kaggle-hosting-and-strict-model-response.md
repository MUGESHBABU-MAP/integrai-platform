# ADR-0011: Temporary Kaggle Qwen hosting and strict model-response contract

- **Status:** Accepted (live end-to-end integration verified for one incident on 2026-12-18; temporary hosting with no production SLA or accuracy evaluation)
- **Date:** 2026-12-18
- **Deciders:** Founding engineering team
- **Amends:** [ADR-0006](0006-model-integration-boundary.md), [ADR-0009](0009-incident-workspace-local-tenant-and-model-boundary.md),
  [ADR-0010](0010-deterministic-mock-provider-policy.md)

## Context

The fine-tuned `Qwen/Qwen3.5-2B` LoRA adapter is served temporarily from a Kaggle
notebook so the existing Next.js → FastAPI → MongoDB incident workflow can be validated against
real model output without paid hosting, local model loading, retraining or modifying the adapter
archive. The base model and revision remain fixed at `Qwen/Qwen3.5-2B` revision
`15852e8c16360a2fea060d615a32b45270f8a8fc`.

Kaggle is not a production inference service. A notebook session can expire, its temporary
tunnel URL can change, the endpoint can be asleep or unavailable, and cold start or inference
can take a long time. There is also a risk that a model response is truncated, malformed, wrapped
in surrounding prose or fences, contains duplicate keys or non-finite numbers, carries the wrong
model/adapter metadata, or is silently replaced by synthetic output. Integration must stay honest
about those limits and must never fabricate a successful triage state.

## Decision

### Temporary hosting and configuration

- `INTEGRAI_MODEL_PROVIDER` defaults to `unavailable`. Selecting `qwen` is explicit, opt-in
  configuration and requires:
  - `INTEGRAI_QWEN_BASE_URL` — temporary Kaggle tunnel base URL (no credentials, query or
    fragment); the provider calls `<base>/health` and `<base>/predict`;
  - `INTEGRAI_QWEN_API_KEY` — bearer token supplied to the notebook through a Kaggle Secret and
    stored only as `SecretStr`; it is never committed, logged or echoed;
  - `INTEGRAI_QWEN_EXPECTED_ADAPTER` — adapter identifier expected in `/predict` metadata,
    configured from the value the notebook actually reports.
- Expected model identity defaults to the unchanged base model and revision. Optional bounded
  settings control the request timeout and shorter health-check timeout.
- The provider sends `Authorization: Bearer <key>` to both `/health` and `/predict`. Missing or
  invalid settings fail configuration/startup; credentials are never hardcoded.
- Selecting `qwen` never falls back to `mock` or `unavailable` as a substitute provider. If the
  endpoint is unreachable, unauthenticated, times out, returns an invalid response or fails
  validation, the incident is still stored with an honest `unavailable` or `failed` triage
  state and `result: null`. The configured provider identity remains reported.
- The HTTP client is asynchronous, shared by the provider instance, uses bounded per-request
  timeouts and is closed during application shutdown. Redirect following is disabled.
- `GET /api/v1/model/status` probes the protected `/health` endpoint with the short timeout and
  returns live availability. Triage orchestration also checks live availability before calling
  `/predict`. A failed probe reports `available: false` with a safe reason, never a fabricated
  result.
- **Documented temporary limits:** Kaggle session expiry ends the endpoint; a changed tunnel URL
  requires updating `INTEGRAI_QWEN_BASE_URL` and restarting/reloading the API configuration; the
  endpoint may be unavailable, cold-starting, rate-limited or slow; no production SLA or uptime
  is claimed. The tunnel URL and API key are not printed in logs.

### Notebook endpoint contract

`GET /health` (bearer-protected):

- Returns HTTP 200 with a JSON object whose `status` is `"ok"`. Additional health fields may be
  present. Any other status, authentication failure, timeout or non-JSON response reports the
  provider unavailable.

`POST /predict` (bearer-protected):

- Request JSON contains the incident context:
  `title`, `description`, `category`, `severity`, `service`, `environment`, `raw_logs`.
- The response must be HTTP 200 JSON with exactly these top-level fields:
  - `raw_output`: the exact decoded model output string, with no backend cleaning or repair;
  - `metadata`: an object with exactly `model`, `model_revision`, `adapter` and
    `hit_max_new_tokens`.
- `model`, `model_revision` and `adapter` must equal the configured expected values.
  `hit_max_new_tokens` must be the boolean `false`; a truncated response is rejected.
- Non-200 statuses are mapped to safe availability or request-failure errors without exposing
  upstream response bodies.

### Strict model-output contract

- The backend owns parsing and validation. It accepts only:
  1. **`raw_json`**: the exact raw output (outer whitespace stripped) is a single JSON object; or
  2. **`single_json_fence`**: the exact raw output is one surrounding Markdown code fence
     (` ```json ... ``` ` or ` ``` ... ``` `) containing one JSON object and nothing else
     outside the fence. There must be no second fence, preceding/succeeding prose or embedded
     fence markers.
- JSON decoding rejects duplicate keys, `NaN`, `Infinity` and `-Infinity`, requires a top-level
  object and performs no trailing-comma repair.
- The parsed object is validated against the backend `TriageResult` schema: all nine fields are
  required, extra fields are forbidden, list constraints are enforced and no field may be filled,
  synthesized, guessed or extracted from prose.
- Any parse, metadata, truncation or schema failure rejects the result. Nothing from an invalid
  response is persisted as triage output; the triage state becomes `failed` with a safe generic
  reason. Raw output is not logged.
- These same strict JSON and `TriageResult` rules apply to the Phase 1 contract-validation report;
  model accuracy, quality or safety claims remain out of scope.

### Evaluation and documentation discipline

- Mocked transport tests demonstrate the provider's logic only. They are not real inference or
  end-to-end evidence, and no evaluation report, accuracy claim or Phase 1 completed result may be
  populated from them.
- Documentation may state that the provider contract is implemented only after tests pass; it may
  claim real Kaggle end-to-end integration only after a live notebook endpoint and actual model
  output complete the workflow.
- No paid model API/hosting is introduced, the model is not loaded on the local Mac, and the
  existing adapter archive is not modified.

## Verification record (2026-12-18)

A live run through the local application succeeded:

- **Endpoint:** bearer-protected Kaggle notebook reached over a temporary authenticated HTTPS
  Pinggy tunnel. The tunnel URL and bearer key are local-only and are not recorded in Git.
- **Model identity:** `Qwen/Qwen3.5-2B` revision
  `15852e8c16360a2fea060d615a32b45270f8a8fc`, LoRA adapter
  `mugeshbabu/integrai-incident-intelligence`.
- **Live status:** `GET /api/v1/model/status` returned `available: true`, `provider: "qwen"`,
  `model: "Qwen/Qwen3.5-2B"`, `synthetic: false`, `reason: null`.
- **Incident:** a SAP S/4HANA → EWM outbound delivery IDoc status 51 incident was submitted through
  the Next.js UI, returned HTTP 201 and was persisted in MongoDB as incident
  `25a3a919-7ee4-4c43-a12c-96415a8c9881`.
- **Triage:** `status: "completed"`, `provider: "qwen"`, `synthetic: false`, `reason: null`, with
  all nine validated `TriageResult` fields (3 probable root causes, 5 diagnostic steps,
  5 recommended actions, 4 missing-information items, 3 uncertainty notes,
  `escalation_required: true`). The incident detail page rendered the stored result.
- **Failure contract:** transport-mocked tests continue to cover timeouts, authentication failure,
  malformed envelopes, metadata mismatch, truncation, prose output and the no-fallback rule.

This record verifies the integration path and strict response contract for one incident. It is not
evidence of accuracy, quality, safety, production availability or an evaluation result, and the
temporary tunnel has no SLA or automated renewal.

## Consequences

- The existing `ModelProvider` boundary, tenant isolation and incident workflow remain intact.
- Kaggle availability and tunnel churn surface as honest `unavailable`/`failed` states rather
  than fabricated output or silent provider fallback.
- A repeat end-to-end run still requires a fresh Kaggle session, the notebook cells matching this
  contract ([runbook Appendix A](../../model/KAGGLE_QWEN_E2E_RUNBOOK.md#appendix-a--notebook-server-cell)),
  the tunnel URL and secret injected into the API environment, and validation of actual output.
  The 2026-12-18 run satisfied this once.
- Configuration must be updated when the adapter metadata identifier or temporary tunnel URL
  changes; this is an operational cost of temporary hosting.

## Alternatives considered

- **Load the model locally or modify/retrain the adapter:** prohibited by project constraints;
  rejected.
- **Use a paid hosted inference API:** violates the no-paid-service constraint; rejected.
- **Silently fall back to mock or unavailable provider output:** hides real failures and can
  confuse synthetic data with inference; rejected.
- **Repair model output by extracting JSON from prose or filling missing fields:** would fabricate
  structured results and contaminate validation; rejected.
- **Accept any model/adapter metadata or truncated output:** would make provenance claims
  unreliable; rejected.

## Open questions / blockers

- The adapter metadata identifier used in the verified run is
  `mugeshbabu/integrai-incident-intelligence`; `/predict` metadata must continue to match it.
- Kaggle session/tunnel lifecycle has no automated renewal; reconfiguration remains manual for
  this temporary setup.
- Evaluation remains pending: the single verified incident is not an evaluation dataset and no
  accuracy, quality or safety metric exists. Repeat-run steps are in
  [docs/model/KAGGLE_QWEN_E2E_RUNBOOK.md](../../model/KAGGLE_QWEN_E2E_RUNBOOK.md); no evaluation
  result may be claimed without scored real predictions.
- A permanent GPU inference endpoint and deployment model are not yet selected; migrating off the
  temporary tunnel is a follow-up milestone.
