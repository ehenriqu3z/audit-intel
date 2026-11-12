# Learning Docs Index

One doc per completed task. Each is 300-700 words and ends with what an
external auditor would ask, and whether we've answered it yet.

**Start here:** [00-map.md](00-map.md) sorts every folder into Data in,
the Engine, or Results out.

| # | Doc | Task | Covers |
| --- | --- | --- | --- |
| 01 | [01-project-structure.md](01-project-structure.md) | T1.1 | Packages, editable installs, lock files, why a pinned environment matters for re-performance |
| 02 | [02-sox-itgc-and-ipe-primer.md](02-sox-itgc-and-ipe-primer.md) | T1.2 | ICFR, ITGCs vs. application controls, IPE completeness/accuracy, review precision, why the tool itself is in scope |
| 03 | [03-common-data-model-and-reference-data.md](03-common-data-model-and-reference-data.md) | T1.3 | Why a shared model makes the engine system-agnostic, and why registers and catalogs are IPE too |
| 04 | [04-synthetic-data-answer-keys-and-negative-tests.md](04-synthetic-data-answer-keys-and-negative-tests.md) | T1.4 | Seeded randomness, why "must not flag" cases matter as much as hits, and boundary testing |
| 05 | [05-connectors-and-strict-mappings.md](05-connectors-and-strict-mappings.md) | T1.5 | The adapter pattern, why a silent mapping default is a classic IPE failure, and how API connectors will plug in |
| 06 | [06-evidence-hashes-manifests-and-code-identity.md](06-evidence-hashes-manifests-and-code-identity.md) | T1.6 | What a hash proves and what it does not, why development/production runs must be distinguishable, and change-management testing |
| 07 | [07-completeness-reconciliation-and-exclusions.md](07-completeness-reconciliation-and-exclusions.md) | T1.7 | Why reconciling a pull to itself is circular, why independent control totals matter, and how exclusions answer "was the population scoped correctly?" |
| 08 | [08-rules-specs-and-traceability.md](08-rules-specs-and-traceability.md) | T1.8 | Spec-to-code-to-test traceability, rule versioning, and why stored inputs answer the accuracy assertion |
| 09 | [09-review-population-and-reviewer-appropriateness.md](09-review-population-and-reviewer-appropriateness.md) | T1.9 | Why reviewing only flagged items fails the precision test, and the independence and self-review requirements |
| 10 | [10-evidence-of-review-and-closed-loop-remediation.md](10-evidence-of-review-and-closed-loop-remediation.md) | T1.10 | What "evidence of review" means to an auditor, why decisions need identity and timestamps, and why remediation must be verified rather than assumed |
| 11 | [11-reperformance-and-tamper-evidence.md](11-reperformance-and-tamper-evidence.md) | T1.11 | How auditors re-perform, why an independent implementation catches errors a single one hides, and the limits of hash-based tamper evidence without object lock |
| 12 | [12-the-evidence-package.md](12-the-evidence-package.md) | T1.12 | How an auditor uses the package, and how it maps to a walkthrough and testing workpaper |
| 13 | [13-auditing-the-auditor-tool.md](13-auditing-the-auditor-tool.md) | T1.13 | How findings are written, how severity is judged, and why independence matters |
| 14 | [14-remediation-and-retest.md](14-remediation-and-retest.md) | T1.14 | Closing findings by re-performing the procedure that found them, binding review to content, and accepting with rationale |
| 15 | [15-phase-1-recap.md](15-phase-1-recap.md) | T1.15 | The whole run and evidence flow in one diagram, and what the phase taught |
| 16 | [16-versioned-evidence.md](16-versioned-evidence.md) | T2.1 | Why evidence must stay verifiable after the code that wrote it changes: schema versions, frozen schemas, and a legacy run as proof |
| 17 | [17-rule-packs-as-plugins.md](17-rule-packs-as-plugins.md) | T2.2 | Plugin contracts, why rule settings get their own schema, and how a pack contract keeps change control small |
