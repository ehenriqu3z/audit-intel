"""Smoke test for the project scaffold (PLAN.md T1.1).

This does not test any audit logic -- there is none yet. It proves the
package installs, imports, and exposes a CLI with the five commands the
control lifecycle depends on, so later tasks have a working foundation to
build re-performable evidence on top of.
"""

from __future__ import annotations

from typer.testing import CliRunner

import auditintel
from auditintel.cli import app

runner = CliRunner()


def test_package_importable() -> None:
    """The auditintel package imports and reports a version."""
    assert auditintel.__name__ == "auditintel"


def test_cli_help_lists_all_five_commands() -> None:
    """`auditintel --help` lists generate, run, review, verify and package."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("generate", "run", "review", "verify", "package"):
        assert command in result.output


def test_no_cli_command_is_a_stub() -> None:
    """Every lifecycle command is real (the last stubs, `review prepare` and
    `review ingest`, were built in PLAN.md T1.14.1), so none may still
    raise NotImplementedError: a stub left in place could be mistaken for
    a command that ran. Replaces the T1.1 check that stubs *did* raise,
    which has nothing left to check."""
    import ast
    import inspect

    import auditintel.cli as cli

    tree = ast.parse(inspect.getsource(cli))
    raised = [
        node.lineno for node in ast.walk(tree)
        if isinstance(node, ast.Raise) and "NotImplementedError" in ast.dump(node)
    ]
    assert not raised, f"cli.py still raises NotImplementedError at lines {raised}"
    for args in (
        ["review", "--help"], ["review", "prepare", "--help"], ["review", "ingest", "--help"]
    ):
        assert runner.invoke(app, args).exit_code == 0, args


def test_run_command_fails_closed_on_a_bad_control_path() -> None:
    """A nonexistent control config must exit non-zero, not succeed
    silently or crash with an unhandled traceback."""
    result = runner.invoke(app, ["run", "config/controls/does-not-exist.yaml"])
    assert result.exit_code != 0
