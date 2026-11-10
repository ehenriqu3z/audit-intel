# Attribute Matrix

## Purpose

This matrix is the spine connecting the control narrative, the risks in
`risk-control-matrix.md`, and the automated tests that prove each control
attribute holds. An external auditor uses this matrix to go from "what
must be true" to "what artifact proves it" to "what test checks it" without
reading engine source code. `auditintel package` (PLAN.md T1.12) updates
the **Status** column to `built` once a passing test and evidence artifact
exist; until then every row is `planned`.

## How to Read This Matrix

Each row has: an **ID** (`A01`, `A02`, ...), the **attribute** itself (a
single testable claim), the **evidence artifact** that would contain proof,
the **producing component** (the module responsible), a **test reference**
(the automated test file and test name, or the `tests/test_audit_docs.py`
path assignment while a component doesn't exist yet), and a **status**
(`planned` or `built`).

## Attribute Matrix

| ID | Attribute | Evidence artifact | Producing component | Test reference | Status |
| --- | --- | --- | --- | --- | --- |
| A01 | Every in-scope population reconciles to an independent control total | `runs/<id>/reconciliation.csv`, `control_totals.json` | `engine/`, `evidence/` | `tests/test_reconciliation.py::test_clean_run_reconciles` (planned) | planned |
| A02 | Every excluded record is logged with its filter and rationale | `runs/<id>/exclusions.csv` | `engine/` | `tests/test_reconciliation.py::test_exclusions_have_rationale` (planned) | planned |
| A03 | Ambiguous or unmapped identity matches fail the run rather than guessing | `runs/<id>/match_report.csv`, `run_log.jsonl` | `engine/` | `tests/test_matching.py::test_ambiguous_match_fails_closed` (planned) | planned |
| A04 | Every rule traces from a written specification to code to a test, including boundary cases | `docs/audit/rule-specifications.md`, `src/auditintel/rules/` | `rules/` | `tests/test_rules.py::test_rule_boundaries` (planned) | planned |
| A05 | Rule logic is independently re-performed and matches | `runs/<id>/flags.parquet` vs. DuckDB re-performance output | `reperform/` | `tests/test_reperform.py::test_reperform_matches_flags` (planned) | planned |
| A06 | The full population is reviewed, not only flagged items, and coverage reconciles to the population | `runs/<id>/review_coverage.csv` | `review/` | `tests/test_review.py::test_coverage_equals_population` (planned) | planned |
| A07 | No reviewer is assigned their own account; privileged items go to an application owner | `runs/<id>/review_population.csv` | `review/` | `tests/test_review.py::test_no_self_review` (planned) | planned |
| A08 | Decisions after the review window are flagged as late | `runs/<id>/review_coverage.csv` | `review/` | `tests/test_review.py::test_late_decisions_flagged` (planned) | planned |
| A09 | Every reviewed item has a decision, reviewer identity, and timestamp | `runs/<id>/review_population.csv` + ingested decisions | `review/` | `tests/test_review.py::test_decision_schema_complete` (planned) | planned |
| A10 | Rubber-stamp review patterns (high volume, low per-item time) are detected against a configured threshold | `runs/<id>/review_exceptions.csv` | `review/` | `tests/test_review.py::test_rubber_stamp_detected` (planned) | planned |
| A11 | Every revoke decision is verified removed (or flagged late/open) in a later extract | `runs/<id>/remediation.csv` | `review/` | `tests/test_review.py::test_remediation_verified` (planned) | planned |
| A12 | Reference data (registers, catalogs, maps) carries version, approval and effective-date metadata, and is rejected if stale as of `as_of_date` | `config/reference/*`, `manifest.json` | `model/`, `evidence/` | `tests/test_config_schema.py::test_stale_reference_data_rejected` (planned) | planned |
| A13 | Evidence is tamper-evident: a one-byte change to any evidence file causes verify to fail, naming the file | `manifest.json` hashes, `auditintel verify` output | `evidence/` | `tests/test_verify.py::test_tamper_detected` (planned) | planned |
| A14 | Identical inputs produce identical run hashes; a dirty working tree is labeled `development`, not `production` | `manifest.json` (`run_classification`) | `evidence/` | `tests/test_manifest.py::test_identical_runs_hash_identical` (planned) | planned |
| A15 | Each run records the exact code identity (git HEAD, dirty flag, hash of `src/`) it ran under | `manifest.json` (`code_identity`) | `evidence/` | `tests/test_manifest.py::test_code_identity_recorded` (planned) | planned |
| A16 | Unmapped values, stale reference data, dropped rows and control-total mismatches fail the run closed rather than defaulting silently | `run_log.jsonl`, exit status | `connectors/`, `engine/` | `tests/test_fault_injection.py::test_each_fault_fails_closed` (planned) | planned |
| A17 | No engine code path makes an LLM or network call; AI involvement is confined to a later, read-only layer that cannot write evidence | `src/auditintel/` (absence of such calls) | all engine modules | `tests/test_architecture.py::test_no_llm_or_network_imports_in_engine` (planned) | planned |

Attribute IDs are referenced by `docs/audit/risk-control-matrix.md`; every
risk there maps to at least one attribute here, and every attribute above
has a non-empty test reference, both enforced by
`tests/test_audit_docs.py`.
