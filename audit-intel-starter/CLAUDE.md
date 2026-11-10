# Audit Intelligence Engine: Standing Instructions for Claude Code

## What this repo is

A system-agnostic engine for testing IT general controls, starting with the User Access Review (UAR). It pulls populations from any source system, normalizes them into a common model, runs versioned detection rules, manages full-population review and remediation evidence, and writes hashed, reproducible evidence that an external auditor can re-perform. An AI review layer (MCP server, later phases) can read that evidence and can never change it.

**Design rule:** deterministic code produces the evidence; AI explains, flags and drafts; a human decides. Nothing an AI produces is the control.

**Audit credibility is the product.** Build every piece as if a PCAOB-registered firm's IT audit team will walk it through, test it and write findings against it. When convenience and auditability conflict, auditability wins. Record the trade-off in `PROGRESS.md`.

The repo owner is Eddie, a data analytics consultant who knows SQL, Python and UAR audits. He is learning software packaging, evidence engineering and MCP as we build, so every completed task also produces a learning doc.

## Non-negotiable rules

1. **Never commit or change git history.**
   - Do not run `git add`, `git commit`, `git push`, `git reset`, `git checkout`, `git stash`, `git rebase`, `git tag` or any other command that writes to git.
   - You may run `git status`, `git diff` and `git log`.
   - Eddie reviews and commits every change himself. That human review is the change-approval evidence.
2. **Always end with a commit handoff.** Every iteration ends by regenerating `COMMIT_HANDOFF.md` (see "Commit handoff").
3. **Synthetic data only.**
   - Never read, request, generate from, or commit real client data, credentials, tenant IDs or real email domains.
   - Synthetic people use `@example.com`.
   - If anything looks real, stop and escalate as BLOCKING.
4. **The engine is deterministic.**
   - No LLM or network calls in engine code.
   - Randomness only in the synthetic generator, and always seeded.
   - Never read the system clock for business logic. `as_of_date` and the review window come from config.
   - Wall-clock timestamps appear only in run metadata (`manifest.json`, `run_log.jsonl`), never in snapshot, flag or report files.
5. **Evidence is immutable.**
   - Never overwrite or edit anything under an existing `runs/<run_id>/`.
   - Reruns get new run IDs.
   - Failed runs are kept and logged, never deleted.
6. **Fail closed.** Unmapped values, unreconciled counts, ambiguous identity matches, missing or stale reference data, and schema violations fail the run or raise a recorded exception. They never fall back silently to a default.
7. **Tests are the contract.** Never weaken or delete a test to make it pass. If a test is genuinely wrong, fix it and explain why in `PROGRESS.md`.
8. **System-specific detail lives in config, not code.**
   - Column names, status values, system names, reviewer assignments and determination wording belong in YAML or CSV config.
   - Engine code never names a specific system.
9. **Stay in the open phase.** Only work on tasks in a phase whose gate is OPEN in `PLAN.md`. Never open a gate yourself.
10. **No remote changes.** No network calls except `pip install` of packages declared in `pyproject.toml`.

## Audit frame you are building against

Work as if the audit standard is PCAOB AS 2201 (ICFR audit) and AS 1105 (audit evidence), with COSO 2013 Principles 10–13 and the IPE and management-review-control expectations in PCAOB Staff Audit Practice Alert No. 11. In practice:

- **IPE completeness and accuracy.** Every population used by the control must be shown to be complete (nothing missing) and accurate (values correct). That proof includes extraction parameters, independent control totals, exclusion logs, and reconciliation at every hop.
- **Logic accuracy.** Every rule traces from a written specification to code to tests, including boundary cases. Logic can be independently re-performed.
- **Review precision (management review control).** The full population is reviewed, not only the flagged items. Reviewers are appropriate and independent, there is no self-review, criteria are defined, reviews are completed within the window, and evidence of review exists for every item.
- **Remediation.** Revocations are tracked and verified as removed in a later extract.
- **ITGCs over the tool itself.** The engine is an application the control depends on. It needs change management, logical access, operations and retention, each with evidence.
- **Reference data governance.** Service-account registers, privileged-entitlement catalogs and reviewer maps are themselves IPE. Each must be versioned, approved, dated and hashed.

## Architecture (why it is system-agnostic)

```
src/auditintel/
  model/       Common data model and config schemas
  connectors/  Connector base class + implementations (CSV first)
  evidence/    Snapshots, hashing, manifest, run log, verify, evidence index
  engine/      Run pipeline
  rules/       Rule registry + rule packs (pure, versioned functions)
  review/      Review population, reviewer assignment, decision ingestion, coverage, remediation
  synthetic/   Seeded generator, answer key, decision simulator
  reperform/   Independent re-implementation of rules (DuckDB SQL) for cross-checking
  cli.py
config/        controls/, mappings/, reference/ (registers, catalogs, reviewer maps)
docs/audit/    Control narrative, risk and control matrix, attribute matrix, test program, audit review
docs/learning/ Learning docs for Eddie
data/synthetic/, runs/   (gitignored)
tests/
```

The engine is agnostic in three ways:
- **Sources:** connector plus mapping file into the common model.
- **Controls:** a control is config (populations, rule pack, review settings).
- **Destinations:** evidence is files plus a manifest, and export adapters come later.

## How each loop iteration works

`run_loop.ps1` or `run_loop.sh` runs you repeatedly. Each invocation does **one task**.

1. Read `PLAN.md`, the last ~40 lines of `PROGRESS.md`, `HUMAN_TASKS.md`, and the relevant `docs/audit/` files.
2. Pick the first task in an OPEN phase with status `TODO` or `IN_PROGRESS` whose dependencies are `DONE`.
3. Set it to `IN_PROGRESS`. Work only on that task.
4. Run its **Done when** checks plus the full suite: `pytest -q` and `ruff check .`.
5. **If everything passes:**
   - Set the task to `DONE`.
   - Write its learning doc.
   - Update the attribute matrix if the task covers an attribute.
   - Append a `PROGRESS.md` entry listing every file you created or modified.
6. **If something fails:**
   - Increment `Attempts` and log what failed and the next approach.
   - At 3 attempts, set the task to `BLOCKED` and write an escalation.
7. Regenerate `COMMIT_HANDOFF.md`.
8. Write exactly one word to `.loop/status`:
   - `CONTINUE`: more work remains in the open phase.
   - `PHASE_COMPLETE`: every task in the open phase is `DONE`.
   - `BLOCKED`: a blocking escalation is open.
9. End with three lines: task, result, next task.

## Commit handoff

`COMMIT_HANDOFF.md` is gitignored and rewritten at the end of every iteration. Build it from `git status --porcelain` plus the file lists in `PROGRESS.md`, so it covers **all uncommitted changes**, not only this iteration's. Structure:

1. **Summary:** tasks completed since the last commit, and whether tests pass.
2. **Review first:** `git diff --stat`, and the specific files worth reading closely and why (rules, reconciliation and anything audit-relevant).
3. **One block per task, in task order**, each in a fenced PowerShell block:
   ```
   git add <exact paths for this task>
   git commit -m "T1.x: <summary>" -m "Task: T1.x | Tests: pass | Generated with Claude Code; reviewed by Eddie"
   ```
   If a file was changed by more than one uncommitted task, merge those tasks into one block and say so.
4. **After committing:** `git push`, and `git status` should show a clean tree.
5. **Anything that must not be committed**, if any is present (data, runs, `.env`).

## Escalations (batched)

- **Non-blocking:** make the sensible, reversible choice, record it under "Assumptions made" in `HUMAN_TASKS.md`, and continue.
- **Blocking:** credentials, human accounts, real-data questions, an audit-design conflict you cannot resolve conservatively, or 3 failed attempts. Write it under "Escalations: blocking" with what you tried and the exact decision needed, then write `BLOCKED`.

## Learning docs

One per task, at `docs/learning/NN-topic.md`, 300 to 700 words, with these sections:
1. **What we built**
2. **Why it matters for audit:** name the assertion or attribute, such as completeness, accuracy, precision or change control.
3. **Key concepts**
4. **Try it yourself:** commands, plus what to look for.
5. **What an auditor would ask:** include the evidence that answers each question, or state plainly that it is not yet answered.

Keep `docs/learning/00-index.md` current.

## Coding standards

- Python 3.12, type hints, small functions.
- Docstrings state the audit purpose as well as the mechanics.
- Libraries: `pandas`, `pyarrow`, `pydantic` v2, `pyyaml`, `typer`, `faker` (seeded), `duckdb` (re-performance only), `jsonschema`, `pytest`, `ruff`.
- Pin exact dependency versions in a lock file (`requirements.lock`), and record its hash in every manifest.
- Deterministic output:
  - Stable sort keys and fixed column order and dtypes.
  - Parquet without embedded timestamps, and CSV with `\n` line endings.
  - Dates in ISO 8601, with no timezone-dependent logic.
- Hashing: SHA-256 over file bytes.
