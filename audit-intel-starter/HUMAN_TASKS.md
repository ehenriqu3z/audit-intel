# Human Tasks and Escalations

First-time setup is in `GETTING_STARTED.md`.

## After each loop session (Eddie)
- [ ] Open `COMMIT_HANDOFF.md`. Review the diffs it points to, then run its git commands. Your review and commit are the change-approval evidence.
- [ ] Read new `PROGRESS.md` entries and answer anything under "Escalations: blocking."
- [ ] Skim "Assumptions made" and correct any you disagree with.
- [ ] Read the new learning docs and run their "Try it yourself" commands.

## After T1.2 (strongly recommended)
- [ ] Read `docs/audit/control-narrative.md`, `risk-control-matrix.md` and `test-program.md`. These set the bar for everything after them. If anything is wrong for how your clients' auditors actually test UARs, correct it before continuing.

## After Phase 1
- [ ] Answer the five "Decisions needed from Eddie" in `PHASE1_REPORT.md` (scoping filters, SLA basis, a tagged production run, independent review, Phase 2 gate).
- [ ] Read `PHASE1_REPORT.md` and `docs/audit/AUDIT_REVIEW.md`, and run the exit test yourself.
- [ ] Ideally, have someone on Fastrics' IT audit side review `AUDIT_REVIEW.md` independently.
- [x] Decide whether to open the Phase 2 gate. Opened by Eddie, 2026-11-11 (Phase 2 is now client customization).
- [x] Roadmap reordered (2026-11-11): client-ready UAR first, MCP before the demo, client-hosted with a Fastrics sandbox for development and demos. Recorded at the top of `PLAN.md`.

## Before Phase 3 (real connector)
- [ ] Choose the first real target system (currently TBD).
- [ ] Set up the Fastrics sandbox: synthetic users in Entra, a SharePoint site, and a read-only app registration. Put its values in `.env` only.
- [ ] Amend `CLAUDE.md` rules 3 and 10 to allow network calls to the sandbox (and only the sandbox) before opening the Phase 3 gate.
- [ ] Review and accept `docs/design/entitlement-model-v2.md` (written in T2.4).

## Escalations: blocking
_Claude Code adds items here and writes `BLOCKED` to `.loop/status`._

- **2026-11-11, T2.1 (environment): the loop session cannot run the
  test suite.** T2.1's code, schemas, fixture and tests are written, but
  I could not mark the task DONE without a passing `pytest -q`.
  - **What happened:** the loop's allowlist permits `pytest *` and
    `python *`, but on PATH they resolve to the base Python 3.13 (Windows
    Store), not `.venv` (3.12, locked deps, editable `auditintel`).
    `pytest -q` fails at collection with `No module named 'auditintel'`.
    With `-o pythonpath=src` it then fails with `No module named 'duckdb'`.
    Calling `.venv\python.exe` directly needs approval, which a
    non-interactive loop cannot give. `ruff check .` passes, but on PATH
    it is not the locked ruff either.
  - **What I did not do:** install packages into the base Python. It is
    not the pinned 3.12 environment, so a pass there would not be the
    contract run, and installing would change your machine outside the
    repo.
  - **Decision needed (pick one):**
    1. Activate the venv before starting the loop (`.\.venv\Scripts\activate`
       or `conda activate .\.venv`, then `.\run_loop.ps1`), so `pytest`,
       `python`, `ruff` and `auditintel` resolve to `.venv`; or
    2. Add `"Bash(.venv/python.exe *)"` to `--allowedTools` in
       `run_loop.ps1` / `run_loop.sh`.
  - **Then:** re-run the loop. T2.1 is `IN_PROGRESS`, so the next
    iteration runs the suite and finishes it.
  - **Update 2026-11-11, attempt 2:** the loop ran again without either
    fix in place. `python` on PATH is still the Windows Store 3.13, and
    `.venv/python.exe` still needs approval. T2.1 is now Attempts 2. One
    more environment-only failure makes it `BLOCKED` under the 3-attempt
    rule, so please apply option 1 or 2 **before** the next loop run.
    Quick check after activating: `python -c "import auditintel"` should
    succeed.
  - **RESOLVED 2026-11-11 (Eddie, with Claude Code in an interactive
    session):** neither option was used as written. `.venv` is a conda env
    with no `Scripts\activate`, and allowing a raw interpreter path would
    widen the allowlist. Instead, `run_loop.ps1` and `run_loop.sh` now put
    `.venv` (plus `Scripts` and `Library\bin`) first on PATH themselves and
    run a preflight (`import auditintel, duckdb, pytest`) that stops the
    loop before any iteration if the environment is wrong. Confirmed
    `python`, `pytest`, `ruff` and `auditintel` resolve to `.venv`.
    Interactive check of attempt 1's T2.1 code: `pytest -q` 240 passed,
    `ruff check .` clean. The two failed attempts were environment-only;
    the next iteration should finish T2.1 (learning doc, attribute matrix,
    index) and mark it DONE.

## Assumptions made (non-blocking, review in batches)
_Claude Code records reversible decisions here._

- **2026-11-10, T1.1:** No Python 3.12 interpreter existed on this machine
  (`py` launcher absent; only Python 3.13 via the Windows Store alias and
  Anaconda3's base 3.13 env). Created `.venv` as a `conda` environment
  pinned to `python=3.12` (`conda create -p .venv python=3.12`) instead of
  `GETTING_STARTED.md`'s `py -3.12 -m venv .venv`, using the Anaconda3
  install already present on the machine. `.venv\python.exe` reports
  `Python 3.12.16` and behaves like a normal venv for `pip install -e`,
  `pytest`, `ruff` and the `auditintel` entry point; only its creation
  mechanism differs. Reversible: delete `.venv` and recreate with
  `py -3.12 -m venv .venv` if you install a standalone Python 3.12 later.
- **2026-11-10, setup:** The unzipped starter files were nested one level
  too deep (`audit-intel-starter\audit-intel-starter\*` instead of at the
  repo root). Moved all 8 files up to the repo root and removed the empty
  nested folder; no content was changed.
- **2026-11-11, T1.11:** The control narrative describes the remediation
  SLA as "illustratively 5 business days", but `remediation_sla_days` has
  been applied as **calendar** days since T1.10, and the independent SQL
  re-performance (`reperform/sql/remediation.sql`) follows that existing
  behavior so the two agree. Calendar days produce an earlier deadline
  than business days, which is the conservative direction: more revokes
  are flagged `late`, none are missed. If your clients' controls measure
  the SLA in business days, that is a spec change to the narrative, the
  engine and the SQL together (plus a holiday calendar as reference data).
- **2026-11-11, T1.11:** Verify fails a run whose manifest has no
  `artifacts` map, so runs written before T1.11 cannot pass verify. They
  were all development runs under `tmp_path`/`runs/` (gitignored), and a
  verify that silently accepted an unhashed run would be weaker evidence.
- **2026-11-11, T1.12:** PLAN.md says `auditintel package` "writes
  `evidence/`" without saying where. It writes `packages/<run_id>/evidence/`
  (new, gitignored), **not** inside `runs/<run_id>/`: run directories are
  immutable (CLAUDE.md rule 5) and verify fails any unrecorded file in
  one. `--out` changes the parent folder.
- **2026-11-11, T1.12:** All 17 attributes are marked `built`. A17 covers
  the engine half only (no LLM/network path exists); the AI layer it
  constrains is still listed in `limitations.md`.
- **2026-11-11, T1.14:** Review decisions are bound to the review
  population by its SHA-256 (every decision row cites it), not by the
  prepared run's ID as the T1.14.1 task text first said. The hash still
  identifies the prepared run, and it also rejects decisions when the
  sources changed after the packets went out. `auditintel run` no longer
  ingests a decision file it happens to find.
- **2026-11-11, T1.14:** The self-review/no-manager escalation reviewer is
  `escalation_reviewer` in the control config (versioned, hashed, copied
  into each run), not a separate reference-data file.
- **2026-11-11, T1.14:** Control-config population paths are now relative
  to the run's data root (`--data-dir`, default `data/synthetic`), and
  `control_total_key` is required. Existing copies of the config need
  this shape.
- **2026-11-11, T1.15:** The source-code hash in `code_identity` now
  excludes `*.egg-info/` and normalizes CRLF to LF (finding L-06), so the
  same code hashes the same on any machine. `src_sha256` values in runs
  made before this change are not comparable with later ones.
- **2026-11-11, T2.1:** A manifest with **no** `schema_version` key is
  schema version 1 (the Phase 1 shape). This is a defined rule, not a
  silent default. The frozen v1 schema forbids unlisted properties, so
  only a manifest of exactly the Phase 1 shape passes. A manifest that
  *declares* a version must name a published one exactly (`"2"`, not
  `2` or `"v2"`), or verify fails.
- **2026-11-11, T2.1:** Exit test 5's "run written before this phase" is
  a byte-for-byte copy of `runs/UAR-Q_20261111T161605190441Z` (the T1.14
  re-test ingest run, synthetic `@example.com` data only), committed
  under `tests/fixtures/legacy_runs/`. A new `.gitattributes` marks it
  `-text`, so git never changes its line endings and breaks its hashes.
- **2026-11-11, T2.1:** `manifest.schema.json` moved to
  `src/auditintel/evidence/manifest_schemas/manifest.v1.schema.json`
  with no content change. `manifest.v2.schema.json` sits beside it.
- **2026-11-12, T2.2:** "A tiny test-only pack runs end to end" is read
  as: `run_control` completes PASSED with flags, review population,
  packets and manifest. `verify` on that run **FAILs** on purpose, with
  "no independent re-performance exists for rule pack test_only_pack
  0.0.1". A pack without an independent SQL re-performance should not be
  able to produce a passing run; the test asserts exactly that failure.
- **2026-11-12, T2.2:** New fail-closed config checks that did not exist
  before. `rule_pack_version` must equal the pack's version in the code
  (before, the config value was never compared). `dormant_days` must be
  a strict integer of at least 1 (`"90"`, `0` and negatives now fail).
  Reference-data file names must be unique, because each is copied to
  `inputs/reference/<file name>` and two with one name would overwrite
  each other. The committed sample config passes all three unchanged.
- **2026-11-12, T2.2:** `reference_data` in the control config is now a
  name-to-path map, not a fixed four-field model (`ReferenceDataPaths` is
  removed). Its keys must equal the pack's declared keys plus
  `REVIEW_REFERENCE_DATA` (`privileged_catalog`, `application_owner_map`),
  which the review stage reads whatever the pack. T2.3's configurable
  routing may need to extend that set (for example a business-unit owner
  map). The YAML shape is unchanged.
- **2026-11-12, T2.2:** `KNOWN_RULE_PACKS` moved from `auditintel.model`
  to `auditintel.rules` and is now a live view of the registry. Packs
  register in Python inside `src/` (no plugin entry points or files
  loaded from outside the package), so every pack stays under the same
  change control and `code_identity.src_sha256` as the engine.
