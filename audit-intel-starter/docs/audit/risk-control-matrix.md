# Risk-Control Matrix: Risks to the Tool Itself

## Purpose

CLAUDE.md names a rule that most UAR automation ignores: **the engine
itself is an application the control depends on**, so it carries its own
risks independent of whether the underlying access review judgment is
sound. This matrix lists those risks, the design feature in this codebase
that mitigates each one, and the control attribute(s) in
`docs/audit/attribute-matrix.md` that the mitigation is tested against.
Every risk below maps to at least one attribute ID, and
`tests/test_audit_docs.py` enforces that the mapping is never left dangling
(an attribute ID that does not exist, or a risk with no attribute at all).

## Risk Categories

The risks are grouped by where in the control lifecycle they occur:
extraction and scoping, mapping and matching, rule logic, reference data
and review governance, remediation, change management and tamper
resistance, operational reliability and timing, and (for later phases)
over-reliance on AI output.

## Risk-Control Matrix

| Risk ID | Risk | Mitigating design feature | Mapped attribute(s) |
| --- | --- | --- | --- |
| R01 | Incomplete extraction: rows silently dropped between the source system and the snapshot | Snapshot row count is reconciled to raw extract count and to an independent control total at every hop; any break fails the run | A01, A16 |
| R02 | Mis-scoped filters: a scoping filter narrows the population without a documented, reviewable reason | Every scoping filter in control config requires a written rationale; config without one is rejected | A02 |
| R03 | Transformation loss: records disappear or are altered while normalizing into the common model | Exclusions are written to `exclusions.csv` with the filter and rationale for every dropped record; unexplained loss fails reconciliation | A02, A16 |
| R04 | Mapping error: an unmapped or mis-synonymed source value is silently defaulted (for example, an unrecognized status code treated as active) | Strict-mode connectors fail the run on any value not in the synonym map, naming the value and row | A16 |
| R05 | Identity mismatch: a duplicate or ambiguous identity key misattributes an account to the wrong person | Matching fails closed on ambiguity and is logged in `match_report.csv` rather than guessing | A03 |
| R06 | Incorrect rule logic: a detection rule does not implement its written specification, including boundary conditions | Each rule traces spec -> code -> test with explicit positive, negative and boundary cases, and is independently re-implemented in DuckDB for cross-checking | A04, A05 |
| R07 | Unapproved or stale reference data: a service-account register, privileged catalog or reviewer map is used past its approval or effective period | Reference-data metadata (`version`, `approved_by`, `approved_on`, `effective_through`) is validated against `as_of_date`; stale or unapproved data fails the run | A12 |
| R08 | Inappropriate reviewer or self-review: an account holder certifies their own access, or a reviewer lacks standing to judge the item | Reviewer assignment is rule-based (manager or application owner); self-review is detected and escalated to the reviewer's manager, never silently allowed | A07 |
| R09 | Incomplete or untimely review: some accounts are never reviewed, or decisions arrive after the window | Review coverage reconciles to the full population (not just flagged items); every item without a timely decision is logged as non-response or late | A06, A08 |
| R10 | Rubber-stamping: a reviewer approves a high volume of items with implausibly little time per item | Rubber-stamp detection compares per-reviewer decision volume and median decision interval against a configured threshold | A10 |
| R11 | Unremediated revocations: a decision to revoke access is recorded but the access is never actually removed | Every revoke is checked against a later (P2) extract and against the remediation SLA; unremediated or late revokes are flagged, never assumed closed | A11 |
| R12 | Unauthorized code or config change: the engine's logic or a control's configuration changes without a traceable, approved record | Every run's manifest records git HEAD, a dirty-tree flag, and a hash over all of `src/`, distinguishing `production` runs (clean tree, tagged) from `development` runs | A15 |
| R13 | Evidence tampering: a snapshot, flag, or report file is altered after the run completes | SHA-256 hashes of every evidence file are recorded in `manifest.json`; `auditintel verify` recomputes and compares them, failing and naming the altered file | A13 |
| R14 | Non-reproducibility: the same inputs produce different outputs on a re-run, undermining re-performance | Deterministic sort keys, fixed column order and dtypes, seeded randomness only in the synthetic generator, and no reliance on wall-clock time in business logic | A14 |
| R15 | Lost or failed runs: a run that errors is deleted or otherwise leaves no record | Failed runs are never deleted; they retain a manifest marked `FAILED` and a run log recording what failed and when | A13, A16 |
| R16 | Timing / as-of drift: the review period or dormancy calculations silently depend on the wall-clock date the engine happened to run on | `as_of_date` and the review window come only from control configuration; the system clock is never read for business logic, only for run metadata timestamps | A01, A14 |
| R17 | AI output relied on as the control (future phases): an AI-generated explanation, draft, or summary is treated as if it were the control's determination | Architecturally, no engine code path makes an LLM or network call; the later MCP review layer is read-only and cannot write evidence, release a determination, or change a decision | A17 |

Every attribute ID referenced above (`A01`-`A17`) is defined in
`docs/audit/attribute-matrix.md`.
