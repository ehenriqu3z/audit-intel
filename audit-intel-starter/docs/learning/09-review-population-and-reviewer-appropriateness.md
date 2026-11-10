# 09 - Review Population and Reviewer Appropriateness

## What we built

`src/auditintel/review/reviewer.py` assigns one reviewer per account:
the application owner for service accounts and any account holding a
privileged entitlement, otherwise the account holder's manager of
record. If no sound manager-based assignment exists at all -- no manager
on file, or a self-referential manager record -- it escalates to a named
fallback rather than guessing, and logs why. `review/population.py`
builds one `ReviewItem` per in-scope account (both directory and ERP),
attaching each account's entitlements and any rule flags from T1.8 purely
as metadata, never as a filter on which accounts appear. `review/pipeline.py`
composes connectors, matching and rule evaluation into
`build_review_population_for_control`, proven against real synthetic data:
296 items (every directory and ERP account), zero self-reviewed items,
every privileged account routed to an application owner, and identical
output across repeated runs. `RunContext.add_review_population` (extending
T1.6's evidence layer again) writes `review_population.csv` and records
its hash in the manifest.

## Why it matters for audit

"Reviewing only flagged items" is a precision failure PCAOB Staff Audit
Practice Alert No. 11 names directly: a detection rule can only catch
what it was written to catch, so a management review control that only
ever looks at flagged items has, in effect, delegated its own judgment to
the rule pack's blind spots. The fix is structural, not a reviewer
instruction: `build_review_population` takes every in-scope account from
T1.7's reconciled population -- full stop -- and *attaches* flags as a
triage hint. Nothing in this pipeline can produce a smaller population by
filtering on whether an account happened to trigger a rule.

## Key concepts

- **Attachment, not filtering.** `flags_by_key` is looked up per account
  purely to populate the `flags` field on an item that already exists in
  the population regardless. Deleting the flags-lookup step entirely
  would shrink no one's workload and change no reviewer assignment --
  that's the structural proof that flags are priority, not scope.
- **Self-review can't arise from a normal org chart.** A manager-of-record
  assignment can only coincide with the account holder if the HRIS data
  itself is self-referential (`identity.manager == identity.identity_id`)
  -- real hierarchies are acyclic. That means "self-review prevention" is
  really a data-integrity guard: detect the degenerate case and escalate
  to a named fallback, rather than trying to compute a "next" manager
  from a record that, by definition, has nowhere sound left to point.
- **Escalation is itself evidence, not silence.** `ReviewerAssignment.escalated`
  and `.escalation_reason` are recorded on every item, whether or not
  escalation happened. A reviewer assignment that quietly fell back to a
  default without saying so would be exactly the kind of silent handling
  CLAUDE.md rule 6 forbids, just moved from rule logic into review logic.
- **Privilege routes the reviewer regardless of match status.** An
  account can be privileged whether or not it matched an identity (a
  service account can hold `SYSTEM_ADMIN` too) -- the privilege check
  happens before the identity-based branch, not as a special case nested
  inside it.

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_reviewer.py tests\test_review_population.py -v
```

Then open `tests/test_reviewer.py::test_self_referential_manager_escalates_and_never_assigns_self`
and change the assertion to check `assignment.reviewer == "e1"` instead
of `!= "e1"` -- watch it fail, which is the test actually proving
something rather than merely existing. Then look at
`data/synthetic/README.md`'s manager org structure (`E1000`, `E1046`,
`E1047`, `E1999`) and confirm none of those relationships is
self-referential -- which is exactly why `escalated count: 0` on the
real synthetic population, and why the self-review test had to be built
from a hand-constructed, not generated, fixture.

## What an auditor would ask

- *"Could a reviewer end up certifying their own access?"* Answered:
  structurally impossible through the manager-of-record path (acyclic
  org data), and explicitly guarded even in the degenerate case
  (`test_self_referential_manager_escalates_and_never_assigns_self`).
- *"Are privileged accounts reviewed by someone with the standing to
  judge them, not just their line manager?"* Answered: every privileged
  account routes to the application owner regardless of who manages the
  account holder (`test_every_privileged_account_goes_to_an_app_owner`).
- *"If I run this twice, do I get the same reviewer assignments?"*
  Answered: `test_assignment_is_deterministic` compares two independent
  builds account-by-account, not just aggregate counts.
- *"Is this wired into `auditintel review prepare` yet?"* Not yet -- the
  CLI's `review` command is still a stub, same open item noted in T1.8's
  entry. `build_review_population_for_control` and
  `RunContext.add_review_population` both exist and are proven correct,
  but no single command runs the whole control end to end yet.
