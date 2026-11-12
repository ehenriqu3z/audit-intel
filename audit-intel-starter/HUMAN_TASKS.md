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
