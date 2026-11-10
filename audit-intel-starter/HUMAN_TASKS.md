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
- [ ] Read `PHASE1_REPORT.md` and `docs/audit/AUDIT_REVIEW.md`, and run the exit test yourself.
- [ ] Ideally, have someone on Fastrics' IT audit side review `AUDIT_REVIEW.md` independently.
- [ ] Decide whether to open the Phase 2 gate.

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
