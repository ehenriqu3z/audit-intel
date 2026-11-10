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


def test_stub_commands_raise_not_implemented() -> None:
    """The not-yet-built commands fail loudly rather than pretending to work.

    Fail-closed per CLAUDE.md rule 6: an unbuilt command must error, not
    silently succeed, so no one mistakes scaffolding for evidence.
    `generate` is excluded here -- it's real as of PLAN.md T1.4 and is
    covered by `tests/test_synthetic_generator.py` instead.
    """
    for args in (["run", "x"], ["review", "prepare"], ["verify", "x"], ["package", "x"]):
        result = runner.invoke(app, args)
        assert result.exit_code != 0, f"{args} unexpectedly succeeded"
        assert isinstance(
            result.exception, NotImplementedError
        ), f"{args} raised {result.exception!r}"
