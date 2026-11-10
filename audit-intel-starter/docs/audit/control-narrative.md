# Control Narrative: UAR-Q (Synthetic Quarterly User Access Review)

This narrative describes the control as an external IT auditor would expect
to find it documented for a walkthrough: what the control is for, who owns
it, what population it covers, how reviewers are assigned, what reviewers
are asked to evaluate, the timing rules, and what evidence the control
leaves behind. Control ID: **UAR-Q**. It is implemented by
`config/controls/uar_quarterly.yaml` (built in PLAN.md T1.3) and is
exercised only against synthetic data (CLAUDE.md rule 3).

## Control Objective

To provide reasonable assurance, on a recurring basis, that user access to
in-scope application and directory accounts remains appropriate: that
accounts belonging to separated identities are revoked, that accounts and
entitlements are traceable to an authorized owner, that privileged and
dormant access is identified and investigated, and that access changes
since the prior review are evaluated and either justified or remediated.
This addresses the ICFR risk that inappropriate or excessive logical access
could allow unauthorized initiation, modification, or concealment of
transactions affecting financial reporting (PCAOB AS 2201).

## Frequency and Control Owner

- **Frequency:** quarterly, aligned to the review window recorded in
  control configuration (`as_of_date` plus the review window dates).
- **Control owner role:** IT Security Manager (or equivalent role named in
  control configuration). The control owner defines the review window,
  remediation SLA, rubber-stamp detection thresholds, and approves
  reference data (service-account register, privileged-entitlement
  catalog, application-owner map) before each cycle.

## In-Scope Systems and Authoritative Source

Phase 1 is proven against three synthetic systems: an HRIS, a directory
(Entra-like), and an ERP system with its own roles table. **HRIS is the
authoritative source of identity truth** — employment status, hire,
termination and rehire dates, department and manager. Directory and ERP
contribute accounts and entitlements, which are matched back to HRIS
identities by normalized identity key (PLAN.md T1.7). An identity that
cannot be matched, or that matches ambiguously, is not silently assumed
to be in or out of scope — the match fails closed and is logged
(`match_report.csv`).

## Review Population

The review population is **every in-scope account and entitlement** in
Directory and ERP, reconciled to an independent control total for each
system and period. Detection-rule flags (R001-R005, specified in
`docs/audit/rule-specifications.md`, built in PLAN.T1.8) are attached to
the population as a **prioritization aid only** — they do not narrow the
population a reviewer is responsible for. Reviewing only flagged items
would fail the management-review-control precision test (PCAOB Staff
Audit Practice Alert No. 11): a reviewer must also catch access that no
automated rule flagged.

## Reviewer Assignment

- **Standard accounts and entitlements:** assigned to the identity's
  manager of record in HRIS at the time the review population is built.
- **Service accounts and privileged entitlements:** assigned to the
  application owner named in the application-owner reference map, because
  a line manager is not positioned to evaluate privileged technical access.
- **Self-review prevention:** if the assigned reviewer is the account
  holder (for example, a manager reviewing their own account), the item is
  escalated to that reviewer's own manager, and the escalation is logged.
  No reviewer certifies their own access.

## Investigation Criteria

A reviewer is expected to retain or revoke every item in their packet, and
to investigate (at minimum) any item falling into one of these categories,
each of which corresponds to a rule in the detection rule pack:

- An account that is active after its identity's termination date.
- An account not traceable to an authorized owner or an approved
  service-account register entry (an orphan account).
- A privileged entitlement with no login evidence for longer than the
  dormancy threshold the control owner has set in configuration, or that
  has never been used.
- An entitlement inconsistent with the identity's current department
  following a role change (a "mover" retaining stale access).
- An entitlement granted since the prior review period, which requires a
  business justification.

Rule thresholds (for example, the exact dormancy day count) are
control-owner-defined and live in `config/controls/uar_quarterly.yaml`,
not in this narrative or in engine code (CLAUDE.md rule 8).

## Review Window, Remediation SLA and Escalation

- **Review window:** the control owner sets the review window as a number
  of business days from population finalization to decision deadline,
  recorded as `review_window_start`/`review_window_end` in control
  configuration. The Phase 1 synthetic control illustratively uses a
  10-business-day window.
- **Remediation SLA:** every `revoke` decision must be verified removed in
  a later extract (P2) within the control-owner-defined SLA, illustratively
  5 business days, recorded as `remediation_sla_days`. A revoke still
  present in the P2 extract after the SLA is an open remediation exception.
- **Escalation of non-response:** a reviewer with no decision recorded by
  the window end is logged as non-response and escalated to the control
  owner; the item remains open until decided.

## Evidence Retained

Each run retains, under `runs/<run_id>/`: source snapshots, `manifest.json`
(hashes, code identity, control totals), `run_log.jsonl`, `exclusions.csv`,
`match_report.csv`, `reconciliation.csv`, `flags.parquet`/`flags.csv`,
`review_population.csv`, per-reviewer packets, ingested decisions,
`review_coverage.csv`, `remediation.csv`, `review_exceptions.csv`, and a
final `evidence/` package with `EVIDENCE_INDEX.md` mapping every artifact
to the control attributes it supports (`docs/audit/attribute-matrix.md`).
