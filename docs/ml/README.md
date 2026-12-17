# ML Dataset Engineering

This folder documents the dataset work completed for the future IntegrAI specialised incident-triage
model. It is documentation only: no model training, fine-tuning, inference, Adaption Labs API call
or evaluation run has been performed, and no trained weights or model metrics exist.

The dataset engineering pipeline lives in [`ml/`](../../ml/) as the independent `integrai-ml`
Python/uv project. Raw data, processed data, splits and generated reports stay local under
`data/` and `reports/` and are ignored by Git.

## Documents

- [DATASET_ENGINEERING_REPORT.md](DATASET_ENGINEERING_REPORT.md) — full audit, cleaning, schema
  validation, taxonomy, severity imbalance, splitting, leakage and reproducibility report with
  exact counts and hashes from the executed pipeline.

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
991 validated triage examples. Model training and model evaluation have not been performed. The
application's model-provider boundary reports unavailable until a trained model and verified
inference endpoint exist; see
[ADR-0006](../architecture/decisions/0006-model-integration-boundary.md) and
[ADR-0009](../architecture/decisions/0009-incident-workspace-local-tenant-and-model-boundary.md).
