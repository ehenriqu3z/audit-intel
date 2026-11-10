# 01 - Project Structure, Editable Installs and Lock Files

## What we built

T1.1 is the scaffold everything else sits on: a proper Python package
instead of a folder of scripts. We added `pyproject.toml` describing the
`auditintel` package in a `src/` layout, a pinned `requirements.lock`, the
full module layout from `CLAUDE.md` (`model/`, `connectors/`, `evidence/`,
`engine/`, `rules/`, `review/`, `synthetic/`, `reperform/`), a `config/`
tree, `docs/audit/` and `docs/learning/`, and a Typer CLI (`auditintel.cli`)
with five stub commands: `generate`, `run`, `review`, `verify`, `package`.
Each stub raises `NotImplementedError` rather than doing nothing silently.
A smoke test proves the package imports, the CLI lists all five commands,
and a stub command fails loudly. We also created a Python 3.12 virtual
environment at `.venv` and installed the package into it with
`pip install -e ".[dev]"`.

## Why it matters for audit

This task has no control logic yet, so it maps to a different assertion:
**reproducibility of the environment itself**, which later supports change
management and re-performance (PCAOB AS 1105). An auditor re-performing a
rule needs to run the *same code against the same dependency versions* the
original run used. `requirements.lock` pins every dependency to an exact
version resolved once, so "it worked on my machine" can't quietly become
"it worked on a different version of pandas." Later, T1.6 records this
lock file's hash and the Python version inside every run's `manifest.json`
— that's the thread connecting "pinned environment" to "evidence that
re-performs identically."

## Key concepts

- **`src/` layout**: the package lives under `src/auditintel/`, not at the
  repo root. This forces tests to import the *installed* package, not
  accidentally pick up files from the current directory — a common source
  of "tests pass here but fail from a clean clone."
- **Editable install (`pip install -e .`)**: installs the package so
  Python imports it from `src/` directly, so code edits take effect
  without reinstalling, while behaving like a real installed package for
  import resolution.
- **Dependency declarations vs. a lock file**: `pyproject.toml` declares
  loose, compatible ranges (what the package is allowed to work with).
  `requirements.lock` is the exact resolved set from one real install —
  every version pinned with `==`. Ranges express intent; a lock file
  freezes fact.
- **Fail-closed stubs**: a command that isn't built yet raises instead of
  returning success. This is the same "fail closed, never silently
  default" principle (`CLAUDE.md` rule 6) applied to scaffolding, not just
  rule logic.

## Try it yourself

```powershell
.\.venv\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\auditintel.exe --help
.\.venv\python.exe -m pytest -q
.\.venv\python.exe -m ruff check .
```

Look for: all five commands listed in `--help`; 3 tests passing; `ruff`
reporting no errors. Then open `requirements.lock` and `pyproject.toml`
side by side — notice the lock file has exact `==` pins where
`pyproject.toml` has ranges like `>=2.6,<3`.

## What an auditor would ask

- *"How do I know this ran with the dependency versions you say it did?"*
  Not yet fully answered: `requirements.lock` exists and is hashable, but
  no run records that hash yet — that lands in T1.6's `manifest.json`
  (`requirements.lock` hash and Python version fields).
- *"What happens if someone runs an unbuilt command?"* Answered: it raises
  `NotImplementedError` with a pointer to the task that builds it, proven
  by `tests/test_smoke.py::test_stub_commands_raise_not_implemented`.
- *"Is the environment itself reproducible from a clean clone?"* Partially
  answered: `pip install -e ".[dev]"` succeeds today; a true from-scratch
  reproduction test (clone, create venv, install, run) is deferred to the
  T1.15 quickstart check.
