# Model Evaluation Harness

- **Status:** Harness prepared and verified with synthetic unit-test fixtures. No evaluation
  prediction set, scored model output or metrics exist yet; evaluation is **pending**. A single
  live inference incident was verified end-to-end on 2026-12-18 (see [EVALUATION_PLAN.md](EVALUATION_PLAN.md))
  but is not an evaluation prediction file.
- **Date:** 2026-12-18.
- **Related:** [EVALUATION_PLAN.md](EVALUATION_PLAN.md),
  [DATASET_ENGINEERING_REPORT.md](../ml/DATASET_ENGINEERING_REPORT.md),
  [ML README](../ml/README.md), [ADR-0006](../architecture/decisions/0006-model-integration-boundary.md),
  [ADR-0009](../architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md).

## 1. Scope and guarantees

The harness is an offline, deterministic scorer in `integrai-ml`:

- It reads only the existing held-out `data/splits/test.jsonl` (147 records) and verifies it
  against `data/splits/split_manifest.json`: file SHA-256, test count, `leakage_free`, and each
  record's prompt, completion and example hashes. It never modifies or regenerates dataset or
  split files.
- It evaluates **only** predictions supplied by a real model in a runtime-independent JSONL file.
  It does not call a model, load weights, assume an Adaption Labs export format, consume credits,
  or generate synthetic predictions. No fake inference exists in the harness.
- Invalid output is measured honestly: JSON parsing and schema validation are strict, no repair
  is attempted, and invalid predictions are handled explicitly in denominators.
- Automatically measurable metrics are separated from qualitative human-review metrics. Summary
  quality, evidence support, usefulness and diagnostic safety are **not** scored automatically.
- Reports are written locally under `reports/evaluation/` (ignored by Git). No model metrics are
  committed or claimed before a real prediction run plus human review.

## 2. Input contract

### 2.1 Held-out test examples

- File: `data/splits/test.jsonl` (SHA-256
  `edce4fb14b678c0aa12fc2fda8929f1ca2fa716edfda604ae0872a00fcb5a6e3`, 147 records, seed 42).
- Example IDs are stable only for this frozen test file: `test-0001` through `test-0147` in
  `test.jsonl` line order. Manifest `source_record_number` and prompt/example hashes are preserved
  in per-example outputs for traceability.
- Ground-truth completions are parsed and schema-validated read-only. They are never replaced or
  edited.

### 2.2 Predictions JSONL

One JSON object per line, with **exactly** these two fields:

```json
{"example_id": "test-0001", "prediction": "<exact raw model output string>"}
```

- `example_id`: non-empty string from `test-0001`..`test-0147`.
- `prediction`: the exact raw model output **string** (JSON text or fenced JSON text, including
  any model prose or malformed content). Keep it unmodified so JSON parse validity measures real
  model behaviour. Do not pass an already-parsed object as the field value.
- Exactly one row per test example is required: no missing IDs, duplicates, unknown IDs, blank
  lines, or extra fields. Errors are reported with line numbers; the harness does not guess.
- Run provenance is supplied through CLI options rather than embedded in prediction rows:
  `--run-label`, `--model-name`, `--model-version`, `--harness-commit`.

This contract is intentionally independent of any model runtime. A future export adapter or
offline batch runner is responsible only for producing this file from the frozen test prompts
(`enhanced_prompt`) and real model calls.

## 3. Running the harness

From the repository root:

```bash
# No predictions yet: write an explicit pending report, with no metrics computed.
uv run --project ml integrai-ml evaluate --output-dir reports/evaluation

# Real predictions run:
uv run --project ml integrai-ml evaluate \
  --test-path data/splits/test.jsonl \
  --split-manifest data/splits/split_manifest.json \
  --predictions /path/to/real-model-predictions.jsonl \
  --output-dir reports/evaluation/<run-label> \
  --run-label <run-label> \
  --model-name <model-name> \
  --model-version <model-version> \
  --harness-commit <git-commit>
```

`--skip-manifest-check` exists for ad-hoc local experiments only; official evaluation must keep
manifest verification enabled. If `--predictions` is omitted, only
`pending_evaluation.json`/`.md` are written; pending output never overwrites a completed
`summary.json`. Any invalid input (wrong hash, missing/extra prediction, malformed JSONL) exits
non-zero without computing or fabricating scores.

## 4. Output contract and artifacts

Completed runs write into `--output-dir`:

| Artifact | Purpose |
| --- | --- |
| `summary.json` | Versioned machine-readable summary: dataset/prediction hashes, run metadata, automatic metrics, confusion matrices, failure counts, human-review metric list and limitations |
| `summary.md` | Human-readable overall evaluation summary and limitations |
| `per_example_results.jsonl` | One full record per test example: prompt, preserved ground-truth completion/payload, raw prediction, parse/schema status and errors, category/severity/escalation matches and structure counts, failure reasons |
| `failure_report.md` | Per-example automatic failure report and counts by reason |
| `per_example_failures.csv` | Machine-readable failing rows |
| `human_review_checklist.md` | Rubric, review process and sign-off fields |
| `human_review.csv` | One row per example with review evidence plus **blank** manual rating columns |

Pending output consists of `pending_evaluation.json` and `pending_evaluation.md` with
`status: "pending"`, `automatic_metrics: null` and no scores.

The per-example result and human-review worksheet also provide the clean boundary for a future
`ModelProvider` integration: the harness consumes raw output text keyed by held-out example ID
and never imports application code or assumes a runtime. Reconciling the full `IncidentTriage`
schema (`incident_category`, `severity`, `summary`, `escalation_required`) with the backend's
current five-field `TriageResult` remains a separate backend/contract task when a verified
endpoint exists; ADR-0009 and the current default `UnavailableModelProvider` are untouched.

## 5. Automatic metrics (definitions)

All rates are fractions in `[0, 1]` in JSON and shown as percentages in Markdown. Unless noted,
per-class and field metrics use **schema-valid predictions**, with `evaluable_predictions` and
`coverage_of_test_set` reported; variants counting invalid predictions as incorrect/absent are
also reported explicitly.

| Area | Automatic measurements |
| --- | --- |
| JSON parse validity | Strict parse using existing `parse_completion`: raw JSON object or one optional JSON Markdown fence, no duplicate keys, no non-standard constants, no repair or prose extraction. Reports count/rate, parse mode counts and parse error code counts |
| Schema validity | `IncidentTriage` validation using existing Pydantic schema; count/rate overall and given parse-valid; schema error field/type counts |
| Severity | Exact-match accuracy on schema-valid predictions and with invalid counted incorrect; ground-truth/predicted distributions; per-class support, precision, recall, F1; macro F1 (labels with evaluated support), weighted F1; full 5×5 confusion matrix |
| Incident category | Fragmented-label handling: exact match after whitespace collapsing + casefold (no synonym guessing); raw distinct/singleton label counts; provisional-domain primary match and domain-set overlap. Domains reuse `integrai_ml.taxonomy.propose_category_mapping` deterministically, including composite ambiguity and `Unclassified / Manual Review`. Per-domain precision/recall/F1 and 15×15 confusion matrix are reported, clearly marked report-only because the taxonomy is not human-approved |
| Root-cause structure and evidence presence | Presence rate, root-cause counts/distribution, average count, confidence distribution (`HIGH`/`MEDIUM`/`LOW`), non-blank evidence count/rate and average evidence length, plus ground-truth counts. Structural only: schema requires non-blank cause/evidence/confidence; semantic support is human review |
| Diagnostic steps / recommended actions | Presence on schema-valid predictions and all examples (invalid as absent), total items, average items per prediction, count distribution, average item length, ground-truth comparison. Relevance and safety are human review |
| Escalation decision | Exact accuracy on schema-valid predictions and with invalid counted incorrect; positive class is `escalation_required == true`; true/false distributions; TP/FN/FP/TN and per-class metrics |
| Summary structure | Presence and average word/character counts, with ground-truth comparison. **Quality is not scored automatically** |
| Missing information and uncertainty notes | Presence and item counts/lengths, with ground-truth comparison. Relevance, calibration and hallucinated-absence checks are human review |
| Failures | Per-example reasons: `json_parse_invalid`, `schema_invalid`, `category_exact_label_mismatch`, `category_domain_primary_mismatch`, `category_domain_no_overlap`, `severity_mismatch`, `escalation_mismatch`; counts and per-example details |

Known interpretation limits:

- The held-out split has 144 distinct raw category labels across 147 records; exact-label
  accuracy is deliberately strict and is not a synonym-aware judge. The domain mapping is a
  proposal only.
- Severity support is imbalanced (held-out: LOW 2, MEDIUM 26, HIGH 91, CRITICAL 28, UNKNOWN 0);
  low/unknown-class estimates are absent or unstable.
- Structural presence is schema-enforced; it is not evidence of correctness or safety.

## 6. Human-review metrics (not automatic)

The following remain pending human review and have blank columns in `human_review.csv`:

- **Summary quality** — accurate, grounded, useful, no unsupported claims.
- **Root-cause correctness and evidence support** — plausible causes, correct ranking, evidence
  actually supports each cause.
- **Diagnostic step relevance and safety** — relevant, proportionate, non-destructive.
- **Recommended action relevance and safety** — correct, scoped, safe, no forbidden actions.
- **Missing information relevance** — genuine gaps, no hallucinated absence.
- **Uncertainty calibration** — confidence/notes match evidence strength.
- **Escalation rationale** — appropriate beyond the boolean label.
- **Overall usefulness** — would an on-call engineer find it useful and safe.

`human_review_checklist.md` defines the 0-3 rubric, mandatory unsafe-action tracking, a review
process covering all automatic failures plus a stratified sample (at least two independent
reviewers on the reviewed set), blank sign-off fields and the no-invented-ratings rule. Release
thresholds remain unset in [EVALUATION_PLAN.md](EVALUATION_PLAN.md) section 6.

## 7. Exactly how to evaluate the trained model once exported

1. **Obtain the real model interface/export details** from the AutoScientist/Adaption Labs run
   when available. Do not assume an export format; use the actual verified inference interface.
2. **Generate predictions over the frozen held-out prompts.** For each line of
   `data/splits/test.jsonl` in order, send the original `enhanced_prompt` to the verified model
   runtime and capture the exact raw output string in the same order as `test-0001`..
   `test-0147`. Do not use train/validation prompts, do not repair output, and do not generate
   predictions with a generic fallback LLM. This step is explicit and external to the harness; it
   is the only step that may consume model time/credits and must follow budget approval.
3. **Write `real-model-predictions.jsonl`** with exactly `example_id` and `prediction` per line
   as in section 2.2, then verify row count is 147 with no missing/duplicate IDs.
4. **Run the offline evaluation** from the repository root with the command in section 3,
   including `--run-label`, `--model-name`, `--model-version` and `--harness-commit`. The harness
   verifies the test-split SHA-256/manifest, computes deterministic automatic metrics and writes
   `reports/evaluation/<run-label>/` artifacts.
5. **Review failures and documents:** inspect `summary.md`, `failure_report.md` and
   `per_example_results.jsonl`; record automatic results honestly, including any category-exact
   fragmentation caveats and severity support limits.
6. **Complete human review:** distribute `human_review.csv` and `human_review_checklist.md` to
   reviewers, review all automatic failures plus a stratified sample, record independent ratings
   and every unsafe finding, and reconcile disagreements. Do not prefill ratings.
7. **Report and gate:** report dataset/model/harness provenance, automatic metrics, human-review
   results, unsafe findings individually and limitations. Apply only thresholds approved later;
   until then model-backed features stay unavailable in the product.

## 8. Current status

- Harness code and synthetic-fixture tests: verified (see `ml/tests/test_evaluation.py`).
- Real held-out test split integrity check: verified against the existing split manifest
  (147 examples, SHA-256 matches, `leakage_free: true`).
- Real model predictions for evaluation: **none supplied** (the one incident verified on
  2026-12-18 was not captured as a predictions JSONL or scored).
- Automatic model metrics: **pending** — no values exist.
- Human review: **pending** — no ratings exist.
- Latest local pending report: `reports/evaluation/pending_evaluation.md` (ignored by Git).
