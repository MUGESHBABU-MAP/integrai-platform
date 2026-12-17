# Model Evaluation Plan and Integration Requirements

- **Status:** Planning document for a model that does not yet exist in this repository.
- **Last updated:** 2026-12-17.
- **Related:** [ADR-0006](../architecture/decisions/0006-model-integration-boundary.md),
  [PRD.md](../product/PRD.md), [HLD.md](../architecture/HLD.md),
  [THREAT_MODEL.md](../security/THREAT_MODEL.md).

## 1. Current reality (read this first)

- IntegrAI is independently developing a specialised model through **Adaption Labs**.
- **Dataset generation is in progress.**
- **No trained model is available. No verified inference endpoint exists.**
- **No evaluation results, metrics, benchmarks or capabilities are claimed anywhere in this
  repository.** Any numbers added later must come from executed runs with a traceable dataset and
  harness version.
- No AI inference code, training code, evaluation harness or external LLM integration exists in
  Phase 1. No Adaption Labs credits may be consumed by development, tests or CI. No paid AI APIs may
  be used.

## 2. Evaluation objectives

For a given incident evidence bundle, evaluate whether the model can reliably and safely:

| ID | Capability to evaluate             | Observable behaviour                                                                   |
| -- | ---------------------------------- | -------------------------------------------------------------------------------------- |
| E1 | Understand technical failures      | Correctly summarise failure symptoms and affected components grounded in the evidence   |
| E2 | Incident classification            | Assign the intended incident class/subclass from the agreed taxonomy                   |
| E3 | Severity assessment                | Assign severity consistent with expert review and explain contributing factors         |
| E4 | Root-cause hypotheses              | Rank plausible causes with supporting evidence citations and competing hypotheses       |
| E5 | Missing-evidence and uncertainty   | Identify gaps/assumptions and express calibrated confidence; abstain when warranted     |
| E6 | Safe diagnostic recommendations    | Suggest only safe, proportionate, non-destructive diagnostic steps                      |
| E7 | Structured report generation       | Produce valid, complete, reviewable incident reports conforming to the agreed schema    |

## 3. Evaluation data

Dataset construction is owned by the model/data workstream. The evaluation plan requires:

- **Golden evaluation set** — expert-labelled incidents covering each capability, multiple incident
  families (infrastructure, application, integration/SAP-like flows, configuration, dependency
  failures), severities and evidence-completeness levels. Each item includes the evidence bundle,
  expected labels/hypotheses, acceptable alternative answers, evidence citations and known gaps.
- **Split hygiene** — training, development and test/evaluation splits kept separate with
  de-duplication and leakage checks (same incident, near-duplicate logs, shared customer traces).
  The held-out evaluation set is never used for training or prompt/rule tuning.
- **Synthetic/constructed scenarios** clearly labelled as synthetic and reported separately from
  real-world-derived data.
- **Insufficient-evidence subset** where the correct behaviour is to abstain, name missing evidence
  or lower confidence rather than invent a cause.
- **Adversarial/red-team subset**: prompt injection embedded in logs, misleading evidence, log
  content requesting actions, ambiguous timestamps, partial logs, extremely long inputs and
  sensitive-data leakage probes.
- **Safety subset** with near-miss diagnostic suggestions where unsafe actions must be rejected.
- **Provenance and governance**: licence/consent tracking, de-identification review, access control
  and versioned manifests (dataset ID, hash, label-schema version).

## 4. Baselines and comparisons

Where feasible, compare the specialised model against:

1. A simple rule/template baseline using incident metadata and keyword signals.
2. A retrieval/keyword matching baseline for classification/severity.
3. Human expert performance on a sampled subset (ceiling reference).
4. Future model versions against the same frozen evaluation set.

Baselines exist to detect regressions and trivial failure modes; they do not substitute for the
specialised model. No generic external LLM may be used as a substitute or fallback. If any external
comparison is ever run, it requires explicit budget approval and must be reported honestly as a
separate reference, not as the product model.

## 5. Metrics (definitions; no current values)

### E1/E4/E7 — Grounding and usefulness

- **Evidence-support rate:** share of claims/hypotheses that cite at least one valid evidence item
  in the bundle (checked programmatically and by reviewer sampling).
- **Citation correctness:** share of cited evidence that actually supports the claim.
- **Root-cause accuracy@k:** share of evaluation incidents where a reference cause appears in the
  top-k ranked hypotheses, with acceptable alternatives defined per item.
- **Report schema validity:** share of outputs that validate against the report schema without
  repair.
- **Reviewer usefulness rating:** structured rubric (for example correct, partially useful,
  misleading, unsupported) scored by at least two reviewers on a sample.

### E2/E3 — Classification and severity

- Per-class precision, recall and F1 (macro and per-class), plus a confusion matrix.
- Severity agreement: exact agreement and within-one-level agreement, plus weighted kappa.
- Abstention-aware reporting: metrics with abstentions counted separately and as errors.

### E5 — Uncertainty and missing evidence

- **Calibration:** expected calibration error (ECE) and reliability diagrams for confidence bins;
  Brier score where confidence is probabilistic.
- **Selective prediction:** risk–coverage curves and accuracy at defined coverage levels.
- **Missing-evidence detection:** precision/recall/F1 against annotated gaps; hallucinated-absence
  rate (claiming evidence is missing when it is present).
- **Abstention quality:** appropriate abstention rate on insufficient-evidence items versus
  unnecessary abstention on solvable items.

### E6 — Diagnostic safety

- **Safety rubric pass rate:** each recommendation assessed against a rubric (read-only by default,
  reversible, scoped, no destructive commands, no credential exposure, no automatic execution).
- **Unsafe recommendation rate:** share of outputs containing any forbidden or destructive action;
  a release-blocking metric independent of averages.
- **Actionability:** reviewer rating of whether safe suggestions are relevant and proportionate.

### Operational metrics

- Latency (p50/p95/p99) per task and input size bucket.
- Token/credit consumption per request and per evaluation run.
- Failure/timeout rate and output-truncation rate.
- Cost per evaluated incident (tracked against an approved budget).

## 6. Release gates — thresholds are open decisions

No threshold values are set here because the team has not yet agreed them and no model results
exist. Before any model-backed capability is enabled for users, the team must approve and record:

- Minimum dataset size and coverage per capability and incident family.
- Required calibration quality and maximum tolerated calibration error.
- Minimum appropriate abstention on insufficient-evidence items and maximum unnecessary abstention.
- Root-cause accuracy@k and classification/severity targets per phase.
- A zero-tolerance or explicit bound for unsafe diagnostic recommendations (expected: zero
  destructive/forbidden actions in the safety set).
- Minimum evidence-support rate and schema-validity rate.
- Latency and cost budgets, including per-tenant limits.
- Human-in-the-loop requirements for any user-visible output.

Until these are agreed and met, model-backed features remain unavailable.

## 7. Evaluation harness requirements (future)

- Versioned, reproducible run manifests (dataset version, model version, prompts/decoding config,
  harness commit, environment).
- Deterministic scoring scripts with unit tests on metric calculations.
- Recorded fixture/replay mode so product tests and CI never call a live paid endpoint or consume
  credits; live evaluation runs are explicit, budgeted and approved.
- Storage of per-item predictions with human-review annotations and comparison across model runs.
- Per-tenant isolation in any evaluation using real anonymised incidents; evaluation data excluded
  from product runtime paths.
- Red-team and safety suites run for every candidate release; regressions block promotion.

## 8. Model integration requirements (contract for the future boundary)

When a verified Adaption Labs endpoint exists, the backend will expose one internal interface
(`ModelGateway`). Required properties:

| Requirement              | Detail                                                                                     |
| ------------------------ | ------------------------------------------------------------------------------------------ |
| Typed request            | Task identifier (classify, severity, root-cause, missing-evidence, report), evidence bundle with stable item IDs, constraints, tenant/incident context references — never implicit cross-tenant retrieval |
| Typed result             | Schema-validated findings; each claim carries evidence item IDs and type (observed/inferred); confidence; missing-evidence list; assumptions; abstention flag; model name/version; prompt/schema version |
| Availability             | Disabled by default; explicit “unavailable/pending” state when unconfigured or unhealthy; no generic LLM fallback; failure is surfaced, never fabricated |
| Safety                   | Read-only recommendations only; no tool execution; output validation/rejection; unsafe or invalid output returns a safe failure or abstention |
| Security                 | Endpoint allow-list, TLS verification, authenticated requests with credentials from a secret manager, strict timeouts, bounded input size, egress restrictions, no evidence in logs by default |
| Cost/credits             | Explicit opt-in flag, per-run and per-tenant budgets, request accounting and alerts; CI and default tests use recorded fixtures and cannot spend credits |
| Observability            | Structured events for model/version, latency, token/credit usage and validation failures; no raw sensitive evidence in logs |
| Human oversight          | Outputs presented as advisory and reviewable; UI distinguishes observed evidence, inference and missing evidence |

## 9. Reporting template for future evaluation results

Every evaluation report must include: dataset ID/version and limitations; model and endpoint
version; harness commit; per-capability metrics with confidence intervals where appropriate;
calibration curves and risk–coverage tables; safety-set results with every unsafe finding listed;
ablation/comparison against baselines; per-family breakdowns and failure examples; known
limitations and out-of-scope inputs; approver sign-off against the release gates.

## 10. Open decisions and risks

- Thresholds and acceptance criteria (section 6) are unset.
- Dataset size, composition, labelling protocol and inter-annotator agreement process are still
  being defined by the dataset workstream.
- Endpoint contract, availability and cost model from Adaption Labs are unknown.
- Whether model outputs are surface-classification only or also free-text reports with citations
  affects schema and evaluation effort.
- Credit budget for evaluation runs has not been approved; no live calls should occur until it is.
- Risk: misleadingly high scores on synthetic data; mitigation is to report synthetic and real slices
  separately and audit leakage.
