# Model Evaluation Plan and Integration Requirements

- **Status:** Evaluation harness prepared; the fine-tuned model lives outside this repository and
  evaluation is pending. Dataset engineering is complete for 991 validated triage examples. A live
  inference integration was verified for one incident on 2026-12-18, but no evaluation prediction
  set, model metrics or human ratings exist.
- **Last updated:** 2026-12-18.
- **Related:** [ADR-0006](../architecture/decisions/0006-model-integration-boundary.md),
  [ADR-0009](../architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md),
  [dataset engineering report](../ml/DATASET_ENGINEERING_REPORT.md),
  [PRD.md](../product/PRD.md), [HLD.md](../architecture/HLD.md),
  [THREAT_MODEL.md](../security/THREAT_MODEL.md),
  [ADR-0011](../architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md).

## 1. Current reality (read this first)

- IntegrAI is independently developing a specialised model through **Adaption Labs**.
- **Dataset engineering is complete** for the local raw dataset: 1,000 source records routed into
  991 validated triage examples, 5 quarantined malformed records, 4 unrelated policy records and 0
  validation failures, split deterministically (seed 42) into 694 train / 150 validation / 147 test
  with zero leakage findings. See [DATASET_ENGINEERING_REPORT.md](../ml/DATASET_ENGINEERING_REPORT.md).
- **No trained weights or production inference endpoint live in this repository.** The
  fine-tuned `Qwen/Qwen3.5-2B` LoRA adapter (`mugeshbabu/integrai-incident-intelligence`) runs in
  a temporary Kaggle GPU session behind the opt-in ADR-0011 contract. A real end-to-end run was
  verified for one incident on 2026-12-18 through a temporary authenticated HTTPS Pinggy tunnel
  (incident `25a3a919-7ee4-4c43-a12c-96415a8c9881`). That verifies the integration path only;
  accuracy, quality, availability and evaluation remain unverified, and mocked transport tests are
  not evaluation evidence.
- **No evaluation results, metrics, benchmarks or capabilities are claimed anywhere in this
  repository.** Any numbers added later must come from executed runs with a traceable dataset and
  harness version. Dataset statistics are not model metrics. The prepared offline harness reports
  evaluation as pending until real model predictions are supplied (see
  [EVALUATION_HARNESS.md](EVALUATION_HARNESS.md)).
- The incident workspace is available (submission, MongoDB storage, listing, detail and structured
  triage display). The backend has one model-provider boundary whose default
  `UnavailableModelProvider` reports unavailable and never fabricates output; stored incidents
  record explicit `unavailable`, `failed` or (only with a real provider) `completed` triage states.
  The runtime `TriageResult` is aligned with the nine-field `IncidentTriage` schema and carries
  explicit `synthetic` metadata; the deterministic, opt-in, dev-only `MockModelProvider` is
  implemented under ADR-0010 (rejected in production), and its output is never evaluation
  evidence.
- Training happens outside this repository and no paid external LLM integration exists. The
  temporary Kaggle-hosted Qwen adapter path (ADR-0011) is opt-in, strictly validated and subject
  to session expiry, changing tunnel URLs and endpoint unavailability. One real inference run was
  verified end-to-end on 2026-12-18; it is not an evaluation result, and no evaluation result may
  be updated without scored real outputs. An offline evaluation harness is prepared in
  `integrai-ml`; it only scores real prediction files and reports pending when none exist. No
  Adaption Labs credits may be consumed by development, tests or CI, and no paid AI APIs may be
  used.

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

Dataset engineering is owned by the model/data workstream and has produced the processing and
splitting pipeline in `ml/` (documented in [docs/ml](../ml/README.md)). The current dataset status
and remaining evaluation-data requirements are:

- **Current dataset** — 991 validated triage examples from 1,000 source records (5 malformed
  quarantined, 4 unrelated policy records separated, 0 validation failures). Splits use seed 42:
  694 train (70.03%), 150 validation (15.14%), 147 test (14.83%), with zero prompt-cluster,
  duplicate or near-duplicate leakage findings across splits. Raw/processed/split hashes and
  per-record provenance are recorded in local manifests. No model training has used these splits.
- **Known dataset limitations** — severity is heavily imbalanced (HIGH 609 / 61.45%, LOW 14 /
  1.41%, UNKNOWN 2 / 0.20%), raw categories are highly fragmented (852 distinct labels across 991
  records, 790 singletons), the proposed 14-domain taxonomy is not human-approved (609 composite
  records flagged), and 8 records are flagged or quarantined for manual review. 3 validated
  records carry review flags, all in train.
- **Golden evaluation set** — expert-labelled incidents covering each capability, multiple incident
  families (infrastructure, application, integration/SAP-like flows, configuration, dependency
  failures), severities and evidence-completeness levels. Each item includes the evidence bundle,
  expected labels/hypotheses, acceptable alternative answers, evidence citations and known gaps.
  The existing held-out test split is the starting point, but expert review and additional
  insufficient-evidence/adversarial/safety slices are still required.
- **Split hygiene** — training, validation and test/evaluation splits kept separate with
  de-duplication and leakage checks (same incident, near-duplicate logs, shared customer traces).
  The held-out evaluation set is never used for training or prompt/rule tuning. Re-run leakage
  checks if the dataset changes.
- **Synthetic/constructed scenarios** clearly labelled as synthetic and reported separately from
  real-world-derived data. Output from any deterministic mock provider (ADR-0010) is never
  evaluation evidence and must never be included in prediction files or evaluation reports.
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

## 7. Evaluation harness (prepared; see EVALUATION_HARNESS.md)

- **Prepared:** offline `integrai-ml evaluate` command scoring real predictions JSONL against the
  manifest-verified 147-example held-out split, with deterministic reports, per-example failures,
  pending mode when no predictions are supplied and a human-review worksheet/checklist.
- **Prepared:** traceable run metadata (dataset/test hashes, predictions hash, run label, model
  name/version, optional harness commit), reusable existing `IncidentTriage`/`parse_completion`
  utilities and unit tests on metric calculations.
- **Prepared:** runtime-independent input contract (manual/offline prediction generation), so the
  harness never calls a model or consumes credits and does not assume any Adaption Labs export
  format.
- **Prepared (contract documented):** automatic versus human-review metric separation; human
  review rubric and blank worksheet. No human ratings or model metrics exist yet.
- **Still future:** automated recorded fixture/replay mode for product tests and CI; storage and
  comparison across multiple model runs with completed human annotations; per-tenant isolation in
  any evaluation using real anonymised incidents; and red-team/safety suites run for every
  candidate release (regressions block promotion).

## 8. Model integration requirements (contract for the future boundary)

The backend already exposes one internal boundary: `ModelProvider` with `TriageRequest`,
`TriageResult`, `ModelProviderInfo` and the default `UnavailableModelProvider`
(see [ADR-0009](../architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md)).
`TriageResult` is aligned with the nine-field `IncidentTriage` schema:
`incident_category`, `severity`, `summary`, `probable_root_causes` (cause, evidence, confidence),
`diagnostic_steps`, `recommended_actions`, `missing_information`, `escalation_required` and
`uncertainty_notes`, with non-empty list constraints. `ModelProviderInfo`, `TriageState` and
`ModelStatusResponse` carry `synthetic: bool = False`, propagated from the provider by the
incident service. `GET /api/v1/model/status` reports provider state (including `synthetic`), and
stored incidents keep explicit `unavailable`/`failed`/`completed` triage states. A deterministic,
dev-only, explicitly opt-in `MockModelProvider` is permitted only under
[ADR-0010](../architecture/decisions/0010-deterministic-mock-provider-policy.md); it is selected
only by explicit configuration, rejected in production, and its output can never be evaluation
evidence or a fallback for real inference.
When a verified Adaption Labs endpoint exists, its adapter must implement this boundary and
satisfy these required properties:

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
- Human taxonomy approval, manual review of the 8 flagged/quarantined records, and handling of the
  severity imbalance (especially LOW 14 records and UNKNOWN 2 records) remain open dataset
  decisions. The proposed taxonomy and splits must not be treated as final training labels.
- Endpoint contract, availability and cost model from Adaption Labs are unknown.
- Whether model outputs are surface-classification only or also free-text reports with citations
  affects schema and evaluation effort; the runtime `TriageResult` now matches the nine-field
  `IncidentTriage` shape, and one live incident produced a schema-valid completed triage on
  2026-12-18, but behaviour across a broader sample and accuracy remain unverified.
- Credit budget for evaluation runs has not been approved; no live calls should occur until it is.
- Risk: misleadingly high scores on synthetic or templated data; mitigation is to report synthetic
  and real slices separately and audit leakage. No model metrics exist yet.
