# Attribute Matrix

## Purpose

This matrix is the spine connecting the control narrative, the risks in
`risk-control-matrix.md`, and the automated tests that prove each control
attribute holds. An external auditor uses this matrix to go from "what
must be true" to "what artifact proves it" to "what test checks it" without
reading engine source code. A row is `built` only when every referenced
test exists and passes, and its evidence artifact is produced by a real
run (PLAN.md T1.12). `tests/test_audit_docs.py` fails if a `built` row
cites a test that does not exist. `auditintel package` writes
`EVIDENCE_INDEX.md`, mapping each run artifact back to these IDs.

A17 is `built` for the engine half of the claim (no LLM or network path
exists). The AI layer itself does not exist yet; see
`docs/audit/limitations.md`.

## How to Read This Matrix

Each row has: an **ID** (`A01`, `A02`, ...), the **attribute** itself (a
single testable claim), the **evidence artifact** that would contain proof,
the **producing component** (the module responsible), a **test reference**
(one or more `tests/<file>.py::<test>` references, separated by `;`), and a **status**
(`planned` or `built`).

## Attribute Matrix

| ID | Attribute | Evidence artifact | Producing component | Test reference | Status |
| --- | --- | --- | --- | --- | --- |
| A01 | Every in-scope population reconciles to an independent control total | `runs/<id>/reconciliation.csv`, `manifest.json` (`sources[].control_total`), `completeness_accuracy_memo.md` | `engine/`, `evidence/` | `tests/test_reconcile.py::test_clean_synthetic_run_reconciles_for_all_three_systems`; `tests/test_reconcile.py::test_control_total_mismatch_fixture_fails_closed`; `tests/test_package.py::test_memo_states_control_totals_exclusions_and_reconciliation`; `tests/test_run_control.py::test_control_total_source_is_retained_and_tamper_evident` | built |
| A02 | Every excluded record is logged with its filter and rationale | `runs/<id>/exclusions.csv`, `inputs/control_config.yaml` | `engine/` | `tests/test_scoping.py::test_in_operator_excludes_records_outside_the_allowed_set`; `tests/test_config_schema.py::test_filter_without_rationale_is_rejected`; `tests/test_reperform.py::test_reperform_matches_flags` | built |
| A03 | Ambiguous or unmapped identity matches fail the run rather than guessing | `runs/<id>/match_report.csv`, `run_log.jsonl` | `engine/` | `tests/test_matching.py::test_ambiguous_identity_fixture_fails_closed`; `tests/test_matching.py::test_duplicate_identity_source_is_caught_before_any_account_matching`; `tests/test_fault_injection.py::test_each_fault_fails_closed` | built |
| A04 | Every rule traces from a written specification to code to a test, including boundary cases | `docs/audit/rule-specifications.md`, `src/auditintel/rules/`, `runs/<id>/flags.csv` | `rules/` | `tests/test_rules.py::test_r003_boundary_exactly_dormant_days_does_not_flag`; `tests/test_rules.py::test_r001_boundary_rehire_does_not_flag`; `tests/test_rules_integration.py::test_end_to_end_flags_exactly_equal_the_answer_key` | built |
| A05 | Rule logic is independently re-performed and matches | `runs/<id>/flags.parquet` vs. DuckDB re-performance output, `verify_report.txt` | `reperform/` | `tests/test_reperform.py::test_reperform_matches_flags`; `tests/test_verify.py::test_altered_threshold_in_test_copy_causes_reperformance_mismatch` | built |
| A06 | The full population is reviewed, not only flagged items, and coverage reconciles to the population | `runs/<id>/review_population.csv`, `review_coverage.csv` | `review/` | `tests/test_review_population.py::test_review_population_equals_every_in_scope_account`; `tests/test_review_ingestion.py::test_coverage_reconciles_to_the_review_population`; `tests/test_run_control.py::test_run_never_picks_up_a_decision_file_implicitly` | built |
| A07 | No reviewer is assigned their own account; privileged items go to an application owner | `runs/<id>/review_population.csv` | `review/` | `tests/test_review_population.py::test_no_reviewer_is_assigned_their_own_account`; `tests/test_review_population.py::test_every_privileged_account_goes_to_an_app_owner`; `tests/test_reviewer.py::test_self_referential_manager_escalates_and_never_assigns_self` | built |
| A08 | Decisions after the review window are flagged as late | `runs/<id>/review_coverage.csv`, `review_exceptions.csv` | `review/` | `tests/test_coverage.py::test_late_decision_is_flagged_with_days_late`; `tests/test_review_ingestion.py::test_exception_counts_by_type_match_the_answer_key` | built |
| A09 | Every reviewed item has a decision, reviewer identity, and timestamp | `runs/<id>/inputs/decisions.csv`, `review_coverage.csv` | `review/` | `tests/test_decisions.py::test_decision_schema_complete`; `tests/test_fault_injection.py::test_each_fault_fails_closed`; `tests/test_run_control.py::test_prepare_then_ingest_produces_full_bound_evidence` | built |
| A10 | Rubber-stamp review patterns (high volume, low per-item time) are detected against a configured threshold | `runs/<id>/review_exceptions.csv` | `review/` | `tests/test_coverage.py::test_rubber_stamp_detected_above_threshold`; `tests/test_coverage.py::test_rubber_stamp_not_flagged_below_threshold`; `tests/test_review_ingestion.py::test_rubber_stamp_reviewer_and_item_count_match_the_plan` | built |
| A11 | Every revoke decision is verified removed (or flagged late/open) in a later extract | `runs/<id>/remediation.csv`, `snapshots/follow_up/` | `review/` | `tests/test_remediation.py::test_revoke_present_past_sla_is_late`; `tests/test_review_ingestion.py::test_remediation_statuses_match_the_plan` | built |
| A12 | Reference data (registers, catalogs, maps) carries version, approval and effective-date metadata, and is rejected if stale as of `as_of_date` | `runs/<id>/inputs/reference/*`, `manifest.json`, `run_log.jsonl` (`check_reference_data`) | `model/`, `evidence/` | `tests/test_config_schema.py::test_reference_data_past_effective_through_is_rejected`; `tests/test_config_schema.py::test_reference_data_approved_after_as_of_date_is_rejected`; `tests/test_fault_injection.py::test_each_fault_fails_closed`; `tests/test_verify.py::test_reference_data_not_effective_on_as_of_date_fails` | built |
| A13 | Evidence is tamper-evident: a one-byte change to any evidence file causes verify to fail, naming the file | `manifest.json` (`artifacts`), `auditintel verify` output | `evidence/` | `tests/test_verify.py::test_tamper_detected`; `tests/test_verify.py::test_added_file_is_detected`; `tests/test_verify.py::test_deleted_file_is_detected` | built |
| A14 | Identical inputs produce identical run hashes; a dirty working tree is labeled `development`, not `production` | `manifest.json` (`artifacts`, `run_classification`) | `evidence/` | `tests/test_verify.py::test_two_fresh_runs_have_identical_content_hashes`; `tests/test_code_identity.py::test_dirty_tagged_tree_is_still_development`; `tests/test_code_identity.py::test_clean_tagged_tree_is_production` | built |
| A15 | Each run records the exact code identity (git HEAD, dirty flag, hash of `src/`) it ran under | `manifest.json` (`code_identity`) | `evidence/` | `tests/test_code_identity.py::test_src_hash_changes_when_source_changes`; `tests/test_code_identity.py::test_src_hash_is_line_ending_independent`; `tests/test_run.py::test_successful_run_produces_a_schema_valid_manifest` | built |
| A16 | Unmapped values, stale reference data, dropped rows and control-total mismatches fail the run closed rather than defaulting silently | `run_log.jsonl`, `manifest.json` (`status`, `failure_reason`), exit status | `connectors/`, `engine/` | `tests/test_fault_injection.py::test_each_fault_fails_closed`; `tests/test_reconcile.py::test_dropped_row_fixture_fails_closed` | built |
| A17 | No engine code path makes an LLM or network call; AI involvement is confined to a later, read-only layer that cannot write evidence | `src/auditintel/` (absence of such calls) | all engine modules | `tests/test_architecture.py::test_no_llm_or_network_imports_in_engine`; `tests/test_architecture.py::test_no_dynamic_code_execution_in_engine` | built |

Attribute IDs are referenced by `docs/audit/risk-control-matrix.md`; every
risk there maps to at least one attribute here, and every attribute above
has a non-empty test reference, both enforced by
`tests/test_audit_docs.py`.
