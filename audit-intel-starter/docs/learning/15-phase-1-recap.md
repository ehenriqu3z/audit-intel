# 15 - Phase 1 Recap

## What we built

A deterministic engine that runs one ITGC (a quarterly user access
review) from source extracts to an auditor-ready evidence package:

```mermaid
flowchart TD
    subgraph Inputs["Inputs (config/, data root)"]
        CFG[control config<br/>paths, filters, thresholds,<br/>escalation reviewer]
        MAP[mappings]
        REF[reference data<br/>+ approval sidecars]
        SRC[source extracts<br/>+ control totals]
    end

    subgraph Prepare["auditintel review prepare  →  runs/&lt;prepare_id&gt;/"]
        COPY[copy every input<br/>into inputs/] --> APPROVE[reference data<br/>approved on as_of_date?]
        APPROVE --> PULL[pull + strict mapping]
        PULL --> SNAP[snapshots/*.parquet]
        SNAP --> RECON[4-hop reconciliation<br/>to control total]
        RECON --> MATCH[identity matching]
        MATCH --> RULES[rules R001-R005<br/>flags.csv]
        RULES --> POP[review_population.csv<br/>sha256 = H]
        POP --> PACKETS[review_packets/*.csv<br/>every row cites H]
    end

    subgraph Review["Reviewers (outside the engine)"]
        DEC[decisions.csv<br/>every row cites H]
    end

    subgraph Ingest["auditintel review ingest  →  runs/&lt;ingest_id&gt;/"]
        REBUILD[rebuild population<br/>from same inputs → H'] --> BIND{H' == H<br/>on every row?}
        BIND -- no --> FAILED[FAILED manifest<br/>decision file retained]
        BIND -- yes --> COV[coverage, exceptions,<br/>remediation vs P2]
    end

    MAN[manifest.json<br/>hash of every file,<br/>code identity]
    VER[auditintel verify<br/>hashes · reconciliation · approval ·<br/>packets · binding · DuckDB re-performance]
    PKG[auditintel package<br/>packages/&lt;id&gt;/evidence/]

    Inputs --> Prepare
    PACKETS --> DEC
    DEC --> Ingest
    Inputs --> Ingest
    Prepare --> MAN
    Ingest --> MAN
    MAN --> VER
    VER -- PASS only --> PKG
```

## Why it matters for audit

Each box answers a question an IT auditor asks about an ITGC that
depends on a tool:

- *Was the population complete and accurate?* Reconciliation, strict
  mapping, and retained control totals.
- *Is the logic right?* A spec, boundary tests, and an independent SQL
  re-performance.
- *Was the review precise?* Every item reviewed, by an appropriate
  reviewer, on time, against the population that was reconciled.
- *Was remediation verified?* Each revoke is checked against a later
  extract.
- *Can the evidence be trusted, and was the tool controlled?* Hashes,
  verify, code identity and classification.

## Key concepts

The ideas that carried the phase:

- **Fail closed.** No silent defaults.
- **Specification before code.**
- **Two independent implementations agreeing.**
- **Evidence that is self-contained and immutable.**
- **Binding to content.**
- **Treating the tool itself as in scope for audit.**

**What the readiness review taught.** 207 passing tests coexisted with
two High findings. Tests prove what the builder thought to check. A test
program checks the claims made to the auditor. Even the wrap-up's
fresh-copy check found one more issue (L-06), because "unchanged code
keeps its identity" had never been tested.

## Try it yourself

Follow `README.md`'s quickstart, then read `PHASE1_REPORT.md` and run
its exit-test commands yourself. Then open `docs/audit/AUDIT_REVIEW.md`
and pick one finding: re-perform its re-test and see whether you reach
the same result.

## What an auditor would ask

- *"Is this ready for reliance?"* **No.** It is ready for an independent
  walkthrough on synthetic data. Logical access, object lock, a real
  connector and independent assurance are all open (`limitations.md`).
- *"What would you test first?"* H-01's binding. Ingest decisions after
  changing a source, and confirm the run fails.
- *"What is still a judgement call?"* L-01 (SLA basis) and L-02 (scoping
  filters). Both are listed for Eddie in `PHASE1_REPORT.md`.
