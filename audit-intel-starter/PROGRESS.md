# Progress Log

Claude Code appends one entry per iteration: date, task ID, result (DONE / attempt failed / BLOCKED), what changed, and what is next.

---

## 2026-11-10 - T1.1 Project scaffold and reproducible environment - DONE

**What changed:**
- `pyproject.toml`: `auditintel` package, `src/` layout, pinned dependency
  ranges (pandas, pyarrow, pydantic v2, pyyaml, typer, click, faker, duckdb,
  jsonschema), `[dev]` extras (pytest, ruff), `auditintel` CLI entry point,
  ruff config, pytest config.
- `requirements.lock`: exact pinned versions from the real install in
  `.venv` (34 packages, no ranges).
- `.gitignore`: extended with packaging/build artifacts
  (`*.egg-info/`, `.eggs/`, `build/`, `dist/`, `*.egg`) and editor/OS cruft.
- Folder layout from `CLAUDE.md`, created with purpose-stating docstrings
  or READMEs:
  - `src/auditintel/{__init__.py,cli.py}`
  - `src/auditintel/{model,connectors,evidence,engine,rules,review,synthetic,reperform}/__init__.py`
  - `config/{controls,mappings,reference}/README.md`
  - `data/synthetic/README.md`
  - `tests/__init__.py`, `tests/test_smoke.py`, `tests/fixtures/faults/README.md`
  - `docs/learning/00-index.md`, `docs/learning/01-project-structure.md`
- `src/auditintel/cli.py`: Typer CLI with `generate`, `run`, `review`,
  `verify`, `package` stub commands, each raising `NotImplementedError`
  (fail closed rather than silently succeeding).
- `tests/test_smoke.py`: package import, `--help` lists all five commands,
  a stub command raises `NotImplementedError`.
- `PLAN.md`: T1.1 status TODO -> DONE, Attempts 0 -> 1.

**Environment note:** no Python 3.12 interpreter was present on this
machine (only 3.13 via the Windows Store alias). `.venv` was created as a
`conda` environment pinned to `python=3.12` (via the Anaconda3 install
already on the machine) rather than `py -3.12 -m venv .venv`, since no
3.12 base interpreter existed to create a stdlib venv from. Functionally
equivalent: `.venv\python.exe` reports `Python 3.12.16` and `pip install
-e ".[dev]"` and the CLI work from it exactly as `GETTING_STARTED.md`
describes. Recorded under "Assumptions made" in `HUMAN_TASKS.md`.

**Tests:** `pytest -q` - 3 passed. `ruff check .` - all checks passed.
`pip install -e ".[dev]"` succeeds. `auditintel --help` lists `generate`,
`run`, `review`, `verify`, `package`.

**Next:** T1.2 Audit design documents (audit-first).

---

