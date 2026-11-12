# The Map: Data In, the Engine, Results Out

Read this first. It sorts every folder into the box it belongs to.
The folders stay where they are; this page is the way to read them.

```
   DATA IN                    THE ENGINE                  RESULTS OUT
 ┌──────────────┐          ┌──────────────────┐         ┌──────────────────┐
 │ config/      │          │ scope            │         │ snapshots        │
 │ connectors/  │ ───────► │ match            │ ──────► │ flags, reports   │
 │ model/       │          │ reconcile        │         │ review packets   │
 │ synthetic/   │          │ rules (flags)    │         │ manifest + log   │
 └──────────────┘          │ review logic     │         │ evidence package │
        ▲                  └──────────────────┘         └────────┬─────────┘
        │                                                        │
        └──────────── reviewer decisions come back in ◄──────────┘

 THE CHECKER (stands outside all three): verify + reperform/
```

The simple three-box picture leaves out two things, and an auditor cares
about both:

1. **The loop.** Review packets go out to reviewers, and their decisions
   come back in as new data. That is why `review prepare` and
   `review ingest` are separate commands, often weeks apart.
2. **The checker.** `verify` and `reperform/` recompute everything
   independently from the run folder. They are the reason the results can
   be trusted, so they sit outside the boxes on purpose.

## Box 1: Data in

Getting source data into one standard shape, and failing loudly if it
doesn't fit.

| Where | What it does |
| --- | --- |
| `config/controls/` | The control's settings: which systems, which files, dates, thresholds, rule pack |
| `config/mappings/` | Per-system translation: column names, status synonyms, ID cleanup |
| `config/reference/` | Approved lists: service accounts, privileged roles, app owners |
| `src/auditintel/model/` | The standard shapes every record must fit (`Identity`, `Account`, `Entitlement`, `ControlConfig`) |
| `src/auditintel/connectors/` | Read a source and apply its mapping. Unknown values fail the run |
| `src/auditintel/engine/populations.py` | The single doorway: loads every population the config names |
| `src/auditintel/synthetic/` | Fake source systems and answer keys, used instead of client data |
| `src/auditintel/review/decisions.py` | The loop: reviewer decisions coming back in, checked before use |

## Box 2: The engine

Pure logic. Data goes in, data comes out, with no files, network or AI.

| Where | What it does |
| --- | --- |
| `engine/scoping.py` | Applies scoping filters and records every exclusion with its reason |
| `engine/matching.py` | Ties each account to one person. Ambiguous matches fail the run |
| `engine/reconcile.py` | Proves nothing was lost: four count checks per system |
| `rules/` | The rule pack (`uar_core` R001-R005): what gets flagged and why |
| `review/population.py`, `reviewer.py` | Builds the full review list and picks an appropriate reviewer |
| `review/coverage.py`, `remediation.py` | Checks the review was complete and on time, and revokes really happened |

## Box 3: Results out

Writing everything down so it can be proven later.

| Where | What it does |
| --- | --- |
| `evidence/snapshot.py` | Freezes the data exactly as used (byte-identical every time) |
| `evidence/manifest.py`, `run_log.py`, `code_identity.py` | Records what ran, on what inputs, with which code, and hashes it all |
| `evidence/run.py` | Creates the run folder and refuses to overwrite an existing one |
| `evidence/package.py` | Builds the auditor-facing package and index |
| `io_utils.py` | Shared writers that make output files reproducible |

## The checker

| Where | What it does |
| --- | --- |
| `evidence/verify.py` | Rechecks hashes, counts, approvals and decision binding |
| `reperform/` | Redoes every rule in DuckDB SQL, written separately from the Python, and compares |

## The conductor

These don't belong to a box; they run the boxes in order:
`cli.py`, `engine/run_control.py`, `review/pipeline.py`.

## Try it yourself

| Command | Box |
| --- | --- |
| `auditintel generate --seed 42` | Data in (makes fake source data) |
| `auditintel review prepare config/controls/uar_quarterly.yaml` | All three, then packets go out |
| `auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv` | The loop: decisions come back in |
| `auditintel verify runs/<run_id>` | The checker |
| `auditintel package runs/<run_id>` | Results out, for the auditor |

Then open a run folder. It follows the same three boxes:

| In `runs/<run_id>/` | Box |
| --- | --- |
| `inputs/`, `snapshots/` | Data in, as actually used |
| `exclusions.csv`, `match_report.csv`, `reconciliation.csv`, `flags.csv` | Engine |
| `review_population.csv`, `review_packets/`, `review_coverage.csv`, `remediation.csv`, `review_exceptions.csv` | Engine results, ready to go out |
| `manifest.json`, `run_log.jsonl` | Results out: the record of the run |

## How new work fits

- **New source system:** Data in only. Add a mapping file (and later a connector).
- **New client tweak:** Data in only. Change config or reference data.
- **New control (JML, SoD):** Engine only. Add a rule pack.
- **New destination (Excel, SharePoint):** Results out only. Add an output adapter.

Most changes should land in one box (plus config). If a change spreads
across several boxes, pause and check the design before building it.
