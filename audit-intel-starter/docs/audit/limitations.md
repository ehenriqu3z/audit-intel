# Limitations: What Phase 1 Does Not Yet Cover

Stating limitations plainly is itself part of audit credibility — a
control package that claims no gaps is less believable than one that names
them. This document is updated as limitations are resolved (PLAN.md T1.14)
or newly discovered (PLAN.md T1.13's `AUDIT_REVIEW.md`), with a rationale
recorded for anything accepted rather than fixed.

## Purpose

To give an external auditor, and Eddie, an honest list of what this engine
does **not** yet prove, so Phase 1's scope is never mistaken for more
assurance than it provides.

## Not Yet Covered

- **Enforced logical access to the tool itself.** Anyone with access to
  this machine and repository can run `auditintel run`, `review ingest`,
  or `verify`. There is no role-based access control distinguishing who
  may execute the engine, ingest decisions, or release evidence. Phase 7
  plans role-based access over config, runs and the release command.
- **Object-lock / WORM evidence storage.** Hashes in `manifest.json` let
  `verify` *detect* tampering after the fact, but nothing today prevents a
  user with filesystem access from deleting or silently replacing an
  entire `runs/<id>/` directory along with its manifest. Phase 7 plans
  object-lock storage.
- **Real source-system APIs.** Phase 1 uses CSV connectors against
  synthetic exports only. No live HRIS, directory, or ERP API connector
  exists yet, so extraction-parameter risks specific to a real API
  (pagination, throttling, incremental vs. full extracts, API-level
  filtering) are not yet exercised. Phase 4 plans a Microsoft Graph
  connector against a test tenant.
- **Segregation of duties enforcement.** The engine does not enforce that
  the person running the control is independent of the person who prepared
  reference data or approved it; this is assumed, not verified in tooling.
- **Independent assurance.** `docs/audit/AUDIT_REVIEW.md` (T1.13) is a
  self-assessment performed by the same process that built the system. It
  is explicitly not a substitute for independent audit testing by a party
  not involved in building the engine.
- **Retention and disposition policy.** Nothing yet enforces how long
  `runs/` evidence is retained or when it may be deleted; this is a manual,
  undocumented practice today.
- **Credential and secrets management.** No control phase in Phase 1
  touches credentials; Phase 3 introduces an API key in `.env` for the
  first time, with its own handling requirements, not yet designed.
- **The AI review layer.** It does not exist yet (Phase 2+). Phase 1's
  architecture only establishes the constraint that it must be read-only
  and cannot write evidence (attribute A17); the layer itself, and testing
  that it behaves that way at runtime, comes later.
- **Statistical sampling.** The Phase 1 test program (`test-program.md`)
  uses 100% examination because the synthetic population is fully known.
  A real production population should use a defined statistical sample
  size, which has not yet been designed.

## Accepted from the Phase 1 Readiness Review

Findings from `AUDIT_REVIEW.md` accepted rather than fixed in T1.14, each
with its rationale:

- **L-01 Remediation SLA basis.** Calendar days, evaluated at a derived
  date, where the narrative's illustrative SLA is business days.
  Accepted: calendar days are conservative (more revokes flagged late,
  none missed). A business-day SLA needs a holiday calendar as approved
  reference data, and the P2 extract date needs recording with the
  follow-up extract. Both belong with the real connector (Phase 4).
- **L-02 Scoping filters cannot exclude anything.** Both sample filters
  exclude values the common model cannot represent (`worker_type` is
  only ever `employee` or `contractor`, and `disabled_placeholder` is not
  an `AccountType`), so `exclusions.csv` is always empty and the
  exclusion path has only been proven by unit tests and by verify's
  exclusion re-performance on empty sets. Accepted for Phase 1: a filter
  that can bite needs either a wider common model (e.g. an `intern`
  worker type) or a different filter field. Both are design decisions for
  Eddie, recorded in `PHASE1_REPORT.md`.
- **L-04 Absolute paths in failure messages.** Source paths in the
  manifest are now relative to the data root (T1.14.2). An exception
  message quoted in `failure_reason` can still contain an absolute local
  path. Accepted: it appears only in FAILED runs, which never verify.

## Found at Phase 1 Wrap-up

- **Evidence is verifiable only by the engine version that wrote it.**
  `manifest.json` carries no schema version, and `verify` validates
  against the current schema only. The T1.13 walkthrough run
  (`runs/UAR-Q_20261111T155348932979Z`), written before the T1.14
  manifest changes, now fails verify on schema, although nothing in it
  changed. Evidence has to stay verifiable for its retention period, so
  before any real run: version the manifest schema, keep every published
  schema, and have verify validate each run against the version it
  declares.

## Planned Resolution

Each item above is either addressed by a specific later phase (noted
inline) or will be re-evaluated at the Phase 1 wrap-up (`PHASE1_REPORT.md`,
T1.15) for whether it should be accepted as an out-of-scope limitation of
this phase, with a rationale, or escalated as a finding in `AUDIT_REVIEW.md`
(T1.13).
