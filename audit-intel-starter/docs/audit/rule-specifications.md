# Rule Specifications: `uar_core` v1.0.0

Each rule below is written first; `src/auditintel/rules/uar_core.py` implements
it exactly, and `tests/test_rules.py` proves positives, negatives and
boundaries against this spec, not against the implementation. The
independent DuckDB re-performance (PLAN.md T1.11) is written from this
document too, never by translating the Python.

All five rules read already-matched, already-reconciled, in-scope data
(PLAN.md T1.7): identities, accounts, their match status, and (for ERP)
their entitlements, enriched with a `privileged` flag by cross-referencing
`config/reference/privileged_entitlement_catalog.csv`.

Since PLAN.md T2.2, `uar_core` is registered as a `RulePack`
(`src/auditintel/rules/pack.py`): it declares its name and version, its
settings model, and the reference data it reads (`service_account_register`,
`privileged_catalog`, `department_entitlement_map`). A control config must
name the same version and supply exactly those reference-data keys plus the
ones the review stage reads (`privileged_catalog`, `application_owner_map`).
The port changed no rule logic.

**Per-rule client settings (PLAN.md T2.3).** A control config may list
rules under `rules:`, by ID. Each entry can disable the rule
(`enabled: false`, which requires a written `rationale`) or override
parameters that belong to that rule (`params:`). The pack declares which
settings belong to which rule: in `uar_core`, only `dormant_days`, which
belongs to R003. A setting may be given in one place only (pack-wide in
`rule_params`, or under its rule), never both. A disabled rule does not
run in the engine and is not re-performed in DuckDB, and the run manifest's
`customization` block and the evidence index list it with its rationale.
Disabling every rule fails the config. The rule logic in this document is
the same under every config; only the parameter values and the set of
rules that run differ.

## R001: Terminated But Active

- **Objective:** detect an account that is active in-scope while its
  holder's identity shows terminated, so that access is revoked promptly
  after separation.
- **Risk addressed:** an ex-employee or ex-contractor retains the ability
  to initiate or approve transactions after their authorization ended.
- **Logic:** for every in-scope account matched to exactly one identity,
  flag if the account's `status` is `active` and the matched identity's
  `status` is `terminated`.
- **Parameters:** none.
- **Boundary behavior:** an identity terminated *exactly on* `as_of_date`
  still has `status == terminated` as of that date (the connector/mapping
  layer resolves status as-of a snapshot date inclusively), so this rule
  flags it like any other termination -- there is no separate boundary
  case in the rule itself; the boundary is in how the identity's status
  was resolved for the period. A rehire (identity re-activated on or
  before `as_of_date`) resolves to `status == active`, so it is excluded
  by the `identity.status == terminated` condition, not by special-casing
  rehires in this rule.
- **Data fields used:** `Account.status`, `Identity.status` (via match).
- **Known limitations:** applies only to matched accounts; an account
  that cannot be matched to any identity is R002's concern, not this
  rule's. Does not consider partial terminations (e.g. a suspension) --
  the identity model's only non-active, non-leave state is `terminated`.

## R002: Orphan Account Not in the Service Register

- **Objective:** detect an account with no traceable owner, so it can be
  investigated and either matched to a real owner, registered as an
  approved service account, or revoked.
- **Risk addressed:** an unauthorized, unexplained, or forgotten account
  persists with no accountable owner.
- **Logic:** for every in-scope account whose match status is
  `unmatched`, flag unless `(system, account_id)` appears in
  `config/reference/service_account_register.csv`.
- **Parameters:** none.
- **Boundary behavior:** a registered service account with no HRIS
  identity is the expected, unremarkable case and must not flag --
  `unmatched` alone is never sufficient; registration status is the
  deciding factor.
- **Data fields used:** match status, `(system, account_id)`, the service
  account register.
- **Known limitations:** does not verify the register entry itself is
  accurate (e.g. that the stated owner is real) -- only that an entry
  exists. Register governance (approval, staleness) is a separate check
  (attribute A12, PLAN.md T1.3).

## R003: Privileged and Dormant

- **Objective:** detect a privileged entitlement that has gone unused
  long enough to question whether it is still needed.
- **Risk addressed:** standing privileged access that nobody is actively
  using is excess risk with no offsetting business benefit.
- **Logic:** for every in-scope ERP account holding at least one
  entitlement flagged `privileged` (via the privileged-entitlement
  catalog), flag if the account has never logged in (`last_login` is
  null), or if `(as_of_date - last_login).days > dormant_days`.
- **Parameters:** `dormant_days` (from `rule_params`, or from
  `rules: {R003: {params: ...}}` in the control config; `90` in the
  standard control, `60` in the sample client variant). Validated before any run by the pack's
  settings model `UarCoreSettings` (PLAN.md T2.2): required, an integer
  of at least 1, and no other setting is accepted, so a misspelling such
  as `dormant_dayz` fails the config instead of running on a default.
- **Boundary behavior:** an account dormant for *exactly* `dormant_days`
  must **not** flag (strictly greater-than); `dormant_days + 1` must
  flag. A privileged account that has never logged in always flags,
  regardless of how recently it was created.
- **Data fields used:** `Entitlement.privileged`, `Account.last_login`,
  `as_of_date`, `dormant_days`.
- **Scope (revised in PLAN.md T1.14.2):** evaluated for systems whose
  entitlement export the control config declares (`entitlements:` on the
  population); in the sample control that is ERP only. The scope is
  configuration, never a system name in rule code.
- **Known limitations:** scoped to ERP only in this rule pack (the only
  system with an entitlements/roles export in Phase 1); a privileged
  directory group (e.g. Domain Admins) is catalogued but not evaluated by
  this rule, since directory has no per-account last-login granularity
  wired into this phase's connector.

## R004: Mover Retaining an Old-Department Entitlement

- **Objective:** detect access that was appropriate for an identity's
  prior department but was never revoked after a department change.
- **Risk addressed:** entitlement creep -- access accumulates across role
  changes instead of being re-evaluated at each change.
- **Logic:** for every in-scope ERP account whose matched identity has a
  `prior_department` different from its current `department`, flag if any
  of the account's current entitlements appears under the *prior*
  department in `config/reference/department_entitlement_map.csv` but
  does **not** appear under the *current* department there.
- **Parameters:** none (the department-entitlement map is reference data,
  not a rule parameter).
- **Boundary behavior:** an entitlement that is valid for *both* the
  prior and current department never flags, even after a department
  change. An identity with no `prior_department` recorded (never moved)
  is never evaluated by this rule.
- **Data fields used:** `Identity.department`, `Identity.prior_department`,
  the account's current entitlements, the department-entitlement map.
- **Known limitations:** only detects entitlements explicitly listed
  under the prior department in the map; an entitlement absent from the
  map entirely (neither department lists it) never flags under this rule,
  even if it is in fact inappropriate -- that gap is a map-governance
  question (is the map complete?), not this rule's.

## R005: Entitlement Added Since the Prior Period

- **Objective:** surface every entitlement grant that is new since the
  last review period, so it can be justified rather than silently
  accumulating.
- **Risk addressed:** access creep between review cycles going
  unexamined because only the current snapshot, not the change, is
  reviewed.
- **Logic:** for every in-scope ERP account, flag if its P1 entitlement
  set contains any entitlement absent from its P0 entitlement set.
- **Parameters:** none.
- **Boundary behavior:** an account present in P1 but entirely absent
  from P0 (a brand-new account) has every P1 entitlement treated as
  newly added. An entitlement present in both periods never flags, even
  if it is privileged.
- **Data fields used:** the account's P0 and P1 entitlement sets.
- **Known limitations:** one flag is raised per account with any new
  entitlement(s), listing all of them in `inputs` -- not one flag per
  entitlement. This is a design choice: a reviewer evaluates one account
  at a time, and a single account with three new entitlements is one
  investigation, not three.
