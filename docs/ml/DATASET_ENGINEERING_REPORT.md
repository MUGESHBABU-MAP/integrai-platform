# Dataset Engineering Report

- **Status:** Completed for the 991 validated triage examples; report generated from the executed
  `integrai-ml` pipeline outputs in `reports/dataset/`, `data/processed/cleaning_manifest.json`
  and `data/splits/split_manifest.json`.
- **Date:** 2026-12-17.
- **Pipeline:** `integrai-ml` 0.1.0 (Python 3.13, Pydantic), deterministic split seed `42`.
- **Scope:** audit, conservative cleaning, schema validation, taxonomy analysis, severity analysis,
  grouped splitting and leakage checks. **Not in scope:** model training, fine-tuning, inference,
  Adaption Labs calls, credit consumption and evaluation runs.

## 1. Source integrity

| Property | Value |
| --- | --- |
| Raw path | `data/raw/incident_triage_instructions.jsonl` |
| Size | 4,636,037 bytes |
| Line count | 1,000 |
| SHA-256 before | `92e2cc8e0c1d9887628496aeef4a11ef1d91483e4857376790527ab7b328efe0` |
| SHA-256 after | `92e2cc8e0c1d9887628496aeef4a11ef1d91483e4857376790527ab7b328efe0` |
| Hash unchanged | `true` |

The pipeline checks the raw file hash before and after every run. The original dataset outside the
repository (`~/Downloads/incident_triage_instructions.jsonl`) is not modified. Raw data, processed
data, splits and reports remain local and are excluded from Git by `.gitignore`.

## 2. Audit and record routing

| Outcome | Count |
| --- | --- |
| Source records | 1,000 |
| Validated triage candidates | 991 |
| Quarantined malformed records | 5 |
| Unrelated policy records (kept separate) | 4 |
| Validation failures | 0 |

Routing is total: `991 + 5 + 4 + 0 = 1,000`. No record was silently discarded. Source field and
duplicate checks over the raw input reported zero issues for every category: `empty_jsonl_line` 0,
`invalid_jsonl_line` 0, `jsonl_record_not_object` 0, `missing_required_source_field` 0,
`empty_required_source_field` 0 and `invalid_source_field_type` 0. Exact duplicate checks over the
validated examples found `0` duplicate prompt groups, `0` duplicate completion groups and `0` extra
duplicate records.

### 2.1 Malformed completions quarantined (5)

Malformed records are placed in `data/processed/quarantined_malformed.jsonl` with source line,
reason code and parse metadata. No automatic repair or embedded-object extraction was attempted.

| Source line | Completion form | Reason code | Parse failure recorded |
| --- | --- | --- | --- |
| 261 | `raw_json_text` | `malformed_json_completion` | Expected `,` delimiter (line 18, column 164, char 1665) |
| 403 | `plain_text` | `malformed_json_completion` | Non-JSON prose precedes the first `{` at char 1297; embedded object not extracted |
| 492 | `raw_json_text` | `malformed_json_completion` | Invalid `\escape` (line 31, column 74, char 2784) |
| 876 | `raw_json_text` | `malformed_json_completion` | Invalid control character (line 13, column 204, char 1157) |
| 938 | `raw_json_text` | `malformed_json_completion` | Invalid `\escape` (line 8, column 46, char 692) |

### 2.2 Unrelated policy records separated (4)

Source lines 588, 774, 860 and 942 contain an unrelated policy-verdict schema (keys:
`category`, `jurisdiction_scope`, `language_detected`, `policy_reference`, `rationale`,
`risk_score`, `verdict`). They are quarantined separately in `data/processed/unrelated_policy.jsonl`
with reason code `unrelated_policy_schema`; they are not coerced into the triage schema.

### 2.3 Validated records flagged for manual review (3)

| Source line | Flag | Treatment |
| --- | --- | --- |
| 325 | `unknown_severity` | Severity kept as `UNKNOWN`; not inferred or relabelled |
| 420 | `unknown_severity` | Severity kept as `UNKNOWN`; not inferred or relabelled |
| 572 | `extra_top_level_fields` | Extra field `packet_capture_filters` preserved |

Including the 5 quarantined records, **8 source records require manual review**.

## 3. Conservative cleaning and normalisation

| Format / action | Count |
| --- | --- |
| Completions that are parseable raw JSON objects | 541 |
| Completions that are parseable fenced JSON objects | 454 |
| Markdown JSON fences removed | 454 |
| Completions canonicalised (fence/formatting changed) | 478 |
| Malformed fenced completions | 0 |
| Prompts with outer whitespace/line-ending changes | 0 |
| Malformed completions quarantined | 5 |

Across all 1,000 source records, completion forms were `raw_json_text` 545, `fenced_markdown` 454
and `plain_text` 1. Normalisation is deliberately minimal: whole-completion JSON fences are
removed, JSON is re-rendered with canonical structural whitespace (478 completions changed), and
prompt outer whitespace/line endings would be normalised (0 prompts needed it). Incident facts,
severity, category labels and string contents are never rewritten or corrected.

## 4. Schema validation

The target Pydantic model is `IncidentTriage` with 9 required fields:

| Field | Contract |
| --- | --- |
| `incident_category` | Non-blank string; no relabelling |
| `severity` | Strict literal: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, `UNKNOWN`; no relabelling |
| `summary` | Non-blank string |
| `probable_root_causes` | Non-empty list of `{cause, evidence, confidence}` objects; confidence in `HIGH`/`MEDIUM`/`LOW`; extra keys allowed |
| `diagnostic_steps` | Non-empty list of non-blank strings |
| `recommended_actions` | Non-empty list of non-blank strings |
| `missing_information` | Non-empty list of non-blank strings |
| `escalation_required` | Strict boolean |
| `uncertainty_notes` | Non-empty list of non-blank strings |

Extra top-level fields are allowed and preserved. Validation results:

| Check | Count |
| --- | --- |
| Validated triage records | 991 |
| Records with all 9 required fields present | 991 |
| Validation failures | 0 |
| Validation failure reason counts | `{}` |
| Malformed records (not schema-validated) | 5 |
| Unrelated policy records (not coerced) | 4 |
| Records with empty `probable_root_causes` / `diagnostic_steps` / `missing_information` | 0 / 0 / 0 |
| Records with empty `uncertainty_notes` or `recommended_actions` | 0 by validation contract |

Structure totals across the 991 validated records:

| Measure | Value |
| --- | --- |
| `probable_root_causes` items | 2,995 |
| Items with `cause` + `evidence` + `confidence` | 2,995 |
| Items missing or blank `evidence` | 0 |
| Root-cause confidence distribution | HIGH 934, MEDIUM 1,329, LOW 732 |
| `diagnostic_steps` items | 4,940 |
| `recommended_actions` items | 4,924 |
| `missing_information` items | 4,610 |
| `uncertainty_notes` items | 3,021 |
| `escalation_required` distribution | `true` 815, `false` 176 |

Source line 572 preserved the extra field `packet_capture_filters` in its validated example.

## 5. Taxonomy analysis

Raw `incident_category` values are preserved unchanged in every example. The taxonomy work is
report-only and produces a proposal, not training labels.

### 5.1 Distribution and naming

| Metric | Value |
| --- | --- |
| Validated records | 991 |
| Distinct raw categories | 852 |
| Categories occurring once | 790 |
| Records with singleton categories | 790 |
| Repeated categories | 62 |
| Records using repeated categories | 201 |

The most frequent raw categories are `infrastructure` (13, 1.31%), `Performance Degradation` (13,
1.31%), `Network Connectivity` (12, 1.21%), then `data_store`,
`Database Performance and Lock Contention` and `Resource Exhaustion` (7 each, 0.71%). Long-tail
singletons dominate the label space.

Naming inconsistencies measured over the validated records:

| Trait | Records | Distinct labels |
| --- | --- | --- |
| Contains slash `/` | 561 | 519 |
| Contains spaced slash ` / ` | 474 | 436 |
| Contains spaced hyphen ` - ` | 78 | 75 |
| Contains underscore `_` | 20 | 14 |
| Contains ampersand `&` | 23 | 23 |
| All lowercase | 39 | 11 |
| Dotted uppercase code style | 6 | 6 |
| Contains a digit | 17 | 16 |
| Case-only variant groups | 0 | 0 |

### 5.2 Proposed canonical taxonomy (v1, proposal only)

Keyword matching is deterministic and auditable. Composite labels can match multiple domains and
are marked for manual review rather than silently collapsed.

| Proposed domain | Primary records | Primary distinct labels |
| --- | --- | --- |
| Security & Access | 168 | 152 |
| Hardware & Firmware | 97 | 92 |
| Network & Connectivity | 176 | 146 |
| Database & Data Store | 116 | 90 |
| Storage & Data Integrity | 70 | 64 |
| Integration & Messaging | 101 | 94 |
| Application & Software | 103 | 92 |
| Platform & Infrastructure | 49 | 37 |
| Configuration & Change | 33 | 30 |
| Performance & Capacity | 61 | 39 |
| Availability & Resilience | 2 | 2 |
| Observability & Monitoring | 4 | 4 |
| Business Process & Domain Workflow | 11 | 10 |
| AI & Model Safety | 0 | 0 |
| Unclassified / Manual Review | 0 | 0 |

Mapping status: `single_domain` 382 records / 295 labels, `composite_ambiguous` 609 records / 557
labels, `unclassified` 0 records / 0 labels. Only single-domain mappings are non-ambiguous keyword
suggestions; the 609 composite records require human taxonomy review. The full per-label proposal
is in `reports/dataset/category_taxonomy_mapping.csv`.

## 6. Severity distribution and imbalance

Severity labels are preserved exactly as observed; none were inferred, corrected or relabelled.

| Severity | Count | % of validated records |
| --- | --- | --- |
| LOW | 14 | 1.41 |
| MEDIUM | 177 | 17.86 |
| HIGH | 609 | 61.45 |
| CRITICAL | 189 | 19.07 |
| UNKNOWN | 2 | 0.20 |

| Imbalance observation | Value |
| --- | --- |
| Majority label | HIGH (609 records, 61.45%) |
| HIGH : LOW count ratio | 43.5 |
| Majority : smallest non-UNKNOWN label ratio | 43.5 |
| UNKNOWN count / share | 2 / 0.20% |

The dataset is strongly skewed toward HIGH severity. LOW (14 records) and UNKNOWN (2 records) are
too small for reliable per-class estimates; future evaluation must report per-class metrics and
treat LOW/UNKNOWN results cautiously. The 2 UNKNOWN records are lines 325
(`API Connectivity/Availability`) and 420 (`Performance Degradation / Availability`), both
preserved as-is.

## 7. Splitting methodology

| Property | Value |
| --- | --- |
| Seed | 42 |
| Target ratios | 70% train / 15% validation / 15% test |
| Algorithm | Deterministic connected-component prompt clustering (exact normalised token equality plus 4-gram Jaccard ≥ 0.80), then severity-stratified grouped allocation using largest-remainder quotas; whole clusters always stay in one split, and group integrity takes priority over exact ratio targets |

| Split | Records | Actual ratio | Prompt clusters | Distinct raw categories |
| --- | --- | --- | --- | --- |
| train | 694 | 0.700303 (70.03%) | 694 | 608 |
| validation | 150 | 0.151362 (15.14%) | 150 | 142 |
| test | 147 | 0.148335 (14.83%) | 147 | 144 |
| Total | 991 | — | 991 | — |

Severity distribution by split:

| Split | LOW | MEDIUM | HIGH | CRITICAL | UNKNOWN |
| --- | --- | --- | --- | --- | --- |
| train | 10 | 124 | 426 | 132 | 2 |
| validation | 2 | 27 | 92 | 29 | 0 |
| test | 2 | 26 | 91 | 28 | 0 |

Review-flagged records all landed in train: line 325 and line 420 (`unknown_severity`) and line 572
(`extra_top_level_fields`). Validation and test contain no flagged records.

Split file hashes:

| File | SHA-256 |
| --- | --- |
| `data/splits/train.jsonl` | `5e4a1d59cfe41208cdc587a2a7c89461470f62f7b97823281a8b033559902f0f` |
| `data/splits/validation.jsonl` | `044a717f2d055e9fe74a4a3305e047a3ded0984e4f0cffee6c794655a2bdf2e1` |
| `data/splits/test.jsonl` | `edce4fb14b678c0aa12fc2fda8929f1ca2fa716edfda604ae0872a00fcb5a6e3` |

## 8. Duplicate, near-duplicate and leakage checks

Prompt similarity method: casefolded alphanumeric token 4-gram shingles with exact Jaccard
similarity, threshold 0.80.

| Check | Result |
| --- | --- |
| Prompt count | 991 |
| Prompt clusters | 991 |
| Singleton clusters | 991 |
| Multi-record clusters | 0 |
| Exact token-duplicate pairs | 0 |
| Near-duplicate pairs (connected components) | 0 |
| Prompt clusters crossing splits | 0 |
| Exact duplicate prompt pairs crossing splits | 0 |
| Near-duplicate prompt pairs crossing splits | 0 |
| Shared prompt hashes across splits | 0 |
| Shared example hashes across splits | 0 |
| Shared completion hashes across splits (diagnostic) | 0 |
| `leakage_free` | `true` |

Because every prompt is its own cluster (no exact or near-duplicate prompt pairs in this dataset),
grouping did not alter the allocation beyond severity-stratified quotas. Whole clusters are still
allocated atomically by construction so the same guarantees hold if future data introduces
duplicates.

## 9. Reproducibility and verification

| Item | Value |
| --- | --- |
| Pipeline / version | `integrai-ml` / `0.1.0` |
| Seed | 42 |
| Raw source SHA-256 | `92e2cc8e0c1d9887628496aeef4a11ef1d91483e4857376790527ab7b328efe0` |
| `data/processed/triage_validated.jsonl` | `ccfed4d7f93244560d3e20e51fb673993174d729555327128ac520df6c55d266` (991 lines) |
| `data/processed/quarantined_malformed.jsonl` | `90580b566052083bca189d2463e2f38320a0045b1617accec03f9da4ab982256` (5 lines) |
| `data/processed/unrelated_policy.jsonl` | `0d8de64c0613247019ea6f797fe2b9393cfc0f6c8d096f36ea952951224cca49` (4 lines) |
| `data/processed/validation_failures.jsonl` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (0 lines) |
| `data/processed/cleaning_manifest.json` | `7f348346dfd6a8d242f3ff8e499dd637cb9ec11d8aef72363e8f5a2a1b3fa5c0` |
| `data/splits/split_manifest.json` | `69558e262295ea02e02b848c5f46d90b1278d6f83f86c7ffffec27e361c57513` |

Reproduction steps:

```bash
cd ml
uv sync --frozen
uv run ruff format --check .
uv run ruff check .
uv run mypy src tests
uv run pytest
uv run integrai-ml prepare
```

Verification performed during dataset engineering:

- Two independent pipeline reruns produced byte-identical processed, split and report outputs.
- ML test suite: 44 tests passing; Ruff format/check, Mypy strict and `uv.lock` checks passed.
- Raw dataset SHA-256 matched before and after every run.
- Manifests retain per-record source line numbers, hashes, parse metadata, review flags, cluster
  identifiers and routing outcomes. Model example files expose only `enhanced_prompt` and cleaned
  `enhanced_completion`.

## 10. Limitations and follow-up work

- **Taxonomy needs human review.** 609 of 991 records (557 of 852 labels) are composite-ambiguous;
  the proposed 14-domain taxonomy is not an approved labelling scheme. Do not train on or report
  taxonomy accuracy against the unapproved proposal.
- **Severe class imbalance.** LOW has 14 validated examples (10 train / 2 validation / 2 test) and
  UNKNOWN has 2 (train only). Macro metrics will be unstable; UNKNOWN cannot be evaluated on
  validation/test without new data or a separate protocol.
- **Manual review pending.** The 8 flagged/quarantined records (lines 261, 325, 403, 420, 492, 572,
  876, 938) and the 4 unrelated policy records (588, 774, 860, 942) have documented routing, but no
  human adjudication has been recorded yet.
- **No content or provenance audit beyond structure.** The pipeline checks structure, hashes and
  lexical duplicates; it does not verify factual correctness of incident content, licence terms,
  synthetic/real provenance or sensitive-data presence.
- **No model results.** No training, fine-tuning, inference or evaluation has been executed. No
  accuracy, calibration, latency or safety metrics exist. The application's triage result contract
  currently mirrors the five structured triage fields displayed in the incident workspace
  (`probable_root_causes` with evidence/confidence, `diagnostic_steps`, `recommended_actions`,
  `missing_information`, `uncertainty_notes`); aligning it with the full dataset schema
  (`incident_category`, `severity`, `summary`, `escalation_required`) is part of the future model
  integration milestone and must follow the evaluation plan.
