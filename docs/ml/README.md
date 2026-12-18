# ML Dataset Engineering

This folder documents the dataset work behind the IntegrAI specialised incident-triage model,
which was fine-tuned outside this repository with Adaption Labs (`Qwen/Qwen3.5-2B` base,
`mugeshbabu/integrai-incident-intelligence` LoRA adapter). This repository contains no training
pipeline, base weights or adapter archive. The offline evaluation harness is prepared and still
reports evaluation as pending; no evaluation prediction set, model metrics or human ratings exist.
A single live inference incident was verified end-to-end on 2026-12-18; it is integration evidence
only, not evaluation data. See [EVALUATION_HARNESS.md](../model/EVALUATION_HARNESS.md).

The dataset engineering pipeline and evaluation harness live in [`ml/`](../../ml/) as the
independent `integrai-ml` Python/uv project. Raw data, processed data, splits and generated reports
stay local under `data/` and `reports/` and are ignored by Git.

## Documents

- [DATASET_ENGINEERING_REPORT.md](DATASET_ENGINEERING_REPORT.md) — full audit, cleaning, schema
  validation, taxonomy, severity imbalance, splitting, leakage and reproducibility report with
  exact counts and hashes from the executed pipeline.
- [EVALUATION_HARNESS.md](../model/EVALUATION_HARNESS.md) — predictions JSONL contract, automatic
  versus human-review metrics, report artifacts and how to evaluate the model once exported.

## Pipeline outputs

| Output | Location | Count |
| --- | --- | --- |
| Raw source (never modified) | `data/raw/incident_triage_instructions.jsonl` | 1,000 lines |
| Cleaning manifest | `data/processed/cleaning_manifest.json` | 1,000 per-record entries |
| Validated triage examples | `data/processed/triage_validated.jsonl` | 991 |
| Quarantined malformed records | `data/processed/quarantined_malformed.jsonl` | 5 |
| Unrelated policy records | `data/processed/unrelated_policy.jsonl` | 4 |
| Validation failures | `data/processed/validation_failures.jsonl` | 0 |
| Split manifest | `data/splits/split_manifest.json` | 991 per-record entries |
| Train / validation / test splits | `data/splits/{train,validation,test}.jsonl` | 694 / 150 / 147 |
| Dataset reports | `reports/dataset/` | audit, schema, category, severity, split (`.md` + `.json`), taxonomy mapping `.csv` |
| Evaluation pending report | `reports/evaluation/pending_evaluation.{md,json}` | explicit pending status; no model metrics exist yet |
| Completed evaluation artifacts | `reports/evaluation/<run-label>/` | summary, failures, per-example results, human-review checklist/CSV (only after real predictions exist) |

## Reproducing the pipeline

Prerequisites: Python 3.13.x and uv. From the repository root:

```bash
cd ml
uv sync --frozen
uv run integrai-ml prepare
```

The command reads `data/raw/incident_triage_instructions.jsonl`, writes processed files, splits and
reports under `data/` and `reports/`, and prints the record counts, seed, leakage result and raw
SHA-256 check. Output paths and the split seed can be overridden with the `prepare` flags
(`--raw`, `--processed-dir`, `--splits-dir`, `--reports-dir`, `--seed`).

Evaluation (offline; no model is called by the harness). From the repository root:

```bash
# Without predictions: writes an explicit pending report and computes no metrics.
uv run --project ml integrai-ml evaluate --output-dir reports/evaluation

# Once real predictions JSONL exists (contract in docs/model/EVALUATION_HARNESS.md):
uv run --project ml integrai-ml evaluate \
  --predictions /path/to/real-model-predictions.jsonl \
  --output-dir reports/evaluation/<run-label> \
  --run-label <run-label> --model-name <model-name> --model-version <model-version>
```

The harness verifies the held-out `data/splits/test.jsonl` against `split_manifest.json` before
scoring. See [EVALUATION_HARNESS.md](../model/EVALUATION_HARNESS.md) for the predictions JSONL
contract, automatic metrics, human-review checklist and artifacts.

ML checks:

```bash
cd ml
uv run ruff format --check .
uv run ruff check .
uv run mypy src tests
uv run pytest
```

## Non-negotiable constraints

- Never modify or overwrite the raw dataset; every run checks its SHA-256 before and after.
- Do not silently repair malformed records, change severity or category labels, or drop records.
- Preserve traceability: source line numbers, hashes, parse metadata, review flags and routing
  outcomes stay in manifests. Model example files contain only prompt/completion fields.
- No Adaption Labs credits or external paid LLM APIs are used by the pipeline, tests or CI.
- No local training, AutoScientist configuration changes or optimisation work belongs in this
  pipeline.
- `reports/dataset/category_taxonomy_mapping.csv` is a proposal only; composite and unclassified
  labels require human review before being used as training targets.

## Current ML status

Dataset engineering (audit, conservative cleaning, schema validation, taxonomy analysis, severity
analysis, deterministic splitting, leakage checks and reproducibility checks) is complete for the
991 validated triage examples. The offline evaluation harness is prepared and verified with
synthetic unit-test fixtures, but no evaluation prediction set has been supplied and model
evaluation is **pending**; no accuracy, validity or quality scores exist.

Model fine-tuning and GPU inference happen outside this repository (Adaption Labs / Kaggle); the
local Mac does not load the weights. The application's model-provider boundary reports unavailable
by default. The explicitly opt-in temporary Kaggle-hosted Qwen adapter provider
([ADR-0011](../architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md))
uses strict response validation and was verified end-to-end for one incident on 2026-12-18 through
a temporary authenticated HTTPS Pinggy tunnel (incident
`25a3a919-7ee4-4c43-a12c-96415a8c9881`). That is integration evidence only; the temporary endpoint
can expire, change URL or become unavailable, and no evaluation result may be derived from one
incident. See
[ADR-0006](../architecture/decisions/0006-model-integration-boundary.md),
[ADR-0009](../architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md)
and [ADR-0011](../architecture/decisions/0011-temporary-kaggle-hosting-and-strict-model-response.md).
