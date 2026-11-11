# Synthetic data (gitignored)

This folder holds the generated synthetic population, control totals, the
answer key and the reviewer-decision file, produced by
`auditintel generate --seed <n>` and `auditintel generate decisions --seed <n> --review-run runs/<prepared_run>`
(PLAN.md T1.4). Its contents are gitignored because they are regenerated
deterministically from a seed; only this README is committed. The
generator itself lives at `src/auditintel/synthetic/`, driven by a single
explicit plan in `src/auditintel/synthetic/plan.py` -- every planted
anomaly below traces to one `PlannedIdentity` or `PlannedAccount` entry
there, and the raw data and the answer key are built from that same plan
so they can never silently drift apart.

All data here is synthetic: every email ends in `@example.com`, no name
or department is a real person's, and no field is derived from a real
system. See CLAUDE.md rule 3.

## Layout

```
hris/{p0,p1,p2}.csv              raw HRIS export, one row per identity
hris/control_totals.json         {"p0": N, "p1": N, "p2": N}
directory/{p0,p1,p2}.csv         raw directory (Entra-like) export
directory/control_totals.json
erp/{p0,p1,p2}_accounts.csv      raw ERP account export
erp/{p0,p1,p2}_roles.csv         raw ERP roles table (account_id, role_code)
erp/control_totals.json
expected_flags.json              the answer key: every account that MUST flag
expected_review_exceptions.json  the answer key: every planted review exception
decisions_p1.csv                 the simulated P1 reviewer decision file
```

Each system uses its own raw column names and status vocabulary on
purpose (CLAUDE.md: a connector plus mapping file, not a code change,
plugs in a new system) -- HRIS uses `Active`/`Terminated`/`LOA`, directory
uses `Enabled`/`Disabled`, ERP uses bare status codes. None of these are
normalized here; that is T1.5's mapping layer.

## Periods

- **P0** (2025-12-31): prior period, before any of P1's planted events
  happened.
- **P1** (2026-03-31, `as_of_date`): current period under review. Every
  planted anomaly is observable here.
- **P2** (2026-04-20): follow-up period, pulled after the remediation SLA
  window, used to verify whether a `revoke` decision actually took effect.

## Planted anomalies (P1), by rule

- **R001 - terminated but active** (5 flag, 1 must-not-flag): identities
  `E9001`, `E9002` (directory) and `E9005`, `E9006` (ERP) are terminated
  before `as_of_date` with their account still active. `E9003` (directory)
  is terminated *exactly on* `as_of_date` -- the inclusive boundary case,
  and still flags. `E9004` was terminated, then rehired before
  `as_of_date`, and correctly shows active -- must **not** flag.
- **R002 - orphan account** (3 flag, 2 must-not-flag): `DIR-ORPHAN-01`,
  `DIR-ORPHAN-02` and `ERP-ORPHAN-01` match no identity and no service
  register entry. `svc-backup-01` (directory) and `svc-integration-01`
  (ERP) are registered in `config/reference/service_account_register.csv`
  and must **not** flag.
- **R003 - privileged and dormant**, ERP only (2 flag, 1 must-not-flag):
  `ERP-9020` (`SYSTEM_ADMIN`, dormant `dormant_days + 1`) and `ERP-9021`
  (`FINANCE_APPROVER`, never logged in) flag. `ERP-9022` (`SYSTEM_ADMIN`,
  dormant *exactly* `dormant_days`) is the boundary case and must **not**
  flag.
- **R004 - mover retaining old-department entitlement**, ERP only (2
  flag): `ERP-9030`'s identity moved IT -> Finance between P0 and P1 but
  kept IT's `SYSTEM_ADMIN`; `ERP-9031` moved Finance -> IT but kept
  Finance's `FINANCE_APPROVER`.
- **R005 - entitlement added since P0**, ERP only (4 flag, 1 privileged):
  `ERP-9040`/`9041`/`9042` each gained a new, non-privileged entitlement in
  P1; `ERP-9043` gained `SYSTEM_ADMIN` (privileged) in P1.
- **Noise that must not flag anything**: `E9050` is a contractor whose
  `termination_date` is a *future* planned end date -- present in the raw
  export but must not be read as "already terminated." `E9051` is on
  leave of absence. `DIR-9060`'s `upn_key` is recorded in lower case, and
  `ERP-9061`'s `emp_ref` has leading whitespace -- both must still match
  their HRIS identity once normalized (T1.7). `E9062`'s HRIS status is
  recorded as the upper-case synonym `ACTIVE` in P1 only.

`expected_flags.json` lists only the must-flag accounts (16 total); the
must-not-flag cases are not supposed to appear in a real run's
`flags.parquet` either -- their absence from both files is the test.

## Planted review exceptions (decisions_p1.csv), 9 total

- **Self-review** (1): `E1048`'s own account is "reviewed" by `E1048`.
- **Late** (2): `E1051`'s and `E1052`'s decisions are dated 2 and 3 days
  after `review_window_end`.
- **Non-response** (3): `E1053`, `E1054`, `E1055` have no decision row.
- **Rubber-stamp** (1 reviewer, 90 items): `E1000` decides all of
  `E1001`-`E1045`'s accounts -- both their directory *and* ERP account
  each, 45 identities x 2 systems -- 3 seconds apart.
- **Remediation** (3 revokes): `DIR-9001` (E9001) and `ERP-9005` (E9005)
  are revoked and correctly removed by P2. `DIR-9002` (E9002) is revoked
  but still present in P2 -- unremediated.
- **Wrong reviewer** (1): `E1049`'s assigned reviewer is their manager,
  but the decision is recorded as made by `E1050` instead.

Every other in-scope account gets an ordinary `retain` decision from its
assigned reviewer (manager of record, or the application owner for
service/privileged accounts), within the review window.

## Reproducibility

`--seed` only varies cosmetic filler detail: department, hire date, and
which filler role an ordinary ERP account holds. The planted anomalies,
org structure (who manages whom) and the answer key are the same for
every seed -- re-running with a different seed never invalidates
`expected_flags.json` or `expected_review_exceptions.json`. The same seed
always produces byte-identical files; see
`tests/test_synthetic_generator.py`.

## Approximate population sizes (seed-independent)

- HRIS: ~200 identities (180 filler + ~20 planted/org-structure).
- Directory: ~217 accounts (filler + 30 secondary admin-use accounts +
  planted).
- ERP: ~78 accounts (65 filler + 13 planted).

Counts are "about" the numbers PLAN.md specifies, not exact -- they shift
by 1-2 between periods as revokes are remediated.
