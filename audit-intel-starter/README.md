# Audit Intelligence Engine

A system-agnostic engine for testing IT general controls, starting with a
quarterly User Access Review (UAR-Q). It pulls populations from source
systems, reconciles them to independent control totals, runs versioned
detection rules, manages full-population review with decisions bound to
the population reviewed, and writes hashed, reproducible evidence that an
auditor can independently re-perform with `auditintel verify`.

**Design rule:** deterministic code produces the evidence; AI explains,
flags and drafts; a human decides. Phase 1 contains no AI at all.

Phase 1 runs on **synthetic data only** (`@example.com` identities).

## Quickstart (Windows PowerShell)

Requires Python 3.12. From this folder:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q                     # all tests should pass
```

Run one complete control cycle:

```powershell
# 1. Synthetic source extracts, control totals and the answer key
auditintel generate --seed 42

# 2. Prepare: extract, reconcile, run rules, build the review population
#    and one packet per reviewer. Note the run ID it prints.
auditintel review prepare config/controls/uar_quarterly.yaml

# 3. Simulated reviewers answer the packets of that prepared run.
#    Every decision cites the review population's SHA-256.
auditintel generate decisions --seed 42 --review-run runs/<prepared_run_id>

# 4. Ingest: rebuild the population from the same inputs and accept the
#    decisions only if they cite that same population. Note the run ID.
auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv

# 5. Independently verify: hashes, reconciliation, control totals,
#    reference-data approval, packets, decision binding, and DuckDB
#    re-performance of every flag and review result. Prints PASS or FAIL.
auditintel verify runs/<ingest_run_id>

# 6. Package the evidence for an auditor (written to packages/<run_id>/).
auditintel package runs/<ingest_run_id>
```

Expect 16 flags, 296 review items in 6 packets, and 9 review exceptions,
each matching the planted answer key in `data/synthetic/`.

## What to read

| If you want to… | Read |
| --- | --- |
| Understand the control | `docs/audit/control-narrative.md` |
| See what each piece proves, and the test that proves it | `docs/audit/attribute-matrix.md` |
| See the self-assessment and its findings | `docs/audit/AUDIT_REVIEW.md` |
| Know what is *not* covered | `docs/audit/limitations.md` |
| Learn the concepts, task by task | `docs/learning/00-index.md` |
| Phase 1 results | `PHASE1_REPORT.md` |

## Layout

```
src/auditintel/   engine (model, connectors, engine, rules, review, evidence,
                  reperform, synthetic, cli)
config/           control config, mappings, approved reference data
docs/audit/       narrative, risk/attribute matrices, test program, audit review
docs/learning/    one learning doc per task
tests/            the contract (pytest)
data/synthetic/, runs/, packages/   generated; gitignored
```

## Working rules

See `CLAUDE.md`. In short: evidence under `runs/` is never edited, every
run gets a new ID, failed runs are kept, unmapped or unreconciled data
fails the run, and nothing system-specific lives in engine code.
