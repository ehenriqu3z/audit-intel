"""Tests for code identity and run classification (PLAN.md T1.6).

Uses isolated temporary git repos rather than this project's own repo --
this repo is almost always dirty and untagged mid-development, so testing
the "clean + tagged" production path against it would be unreliable.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from auditintel.evidence import compute_code_identity, run_classification


def _git(args: list[str], repo: Path) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _init_repo_with_src(repo: Path) -> None:
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(["init", "-q"], repo)
    _git(["config", "user.email", "test@example.com"], repo)
    _git(["config", "user.name", "Test"], repo)
    _git(["add", "."], repo)
    _git(["commit", "-q", "-m", "initial"], repo)


def test_clean_untagged_tree_is_development(tmp_path: Path) -> None:
    _init_repo_with_src(tmp_path)
    identity = compute_code_identity(tmp_path)
    assert identity.dirty is False
    assert run_classification(tmp_path, identity) == "development"


def test_clean_tagged_tree_is_production(tmp_path: Path) -> None:
    _init_repo_with_src(tmp_path)
    _git(["tag", "v1.0.0"], tmp_path)
    identity = compute_code_identity(tmp_path)
    assert identity.dirty is False
    assert run_classification(tmp_path, identity) == "production"


def test_dirty_tagged_tree_is_still_development(tmp_path: Path) -> None:
    """A dirty tree is development even if an earlier commit was tagged --
    the tag alone is not enough to call a run production."""
    _init_repo_with_src(tmp_path)
    _git(["tag", "v1.0.0"], tmp_path)
    (tmp_path / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    identity = compute_code_identity(tmp_path)
    assert identity.dirty is True
    assert run_classification(tmp_path, identity) == "development"


def test_src_hash_changes_when_source_changes(tmp_path: Path) -> None:
    _init_repo_with_src(tmp_path)
    before = compute_code_identity(tmp_path)
    (tmp_path / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    after = compute_code_identity(tmp_path)
    assert before.src_sha256 != after.src_sha256


def test_src_hash_is_independent_of_git(tmp_path: Path) -> None:
    """The content hash over src/ must work even without a git repo at
    all -- it is a second, independent way to identify code, not merely
    derived from git state."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    identity = compute_code_identity(tmp_path)
    assert identity.git_head is None
    assert identity.dirty is False
    assert len(identity.src_sha256) == 64


def test_src_hash_ignores_install_metadata_and_bytecode(tmp_path: Path) -> None:
    """Finding L-06 (found in T1.15): `pip install -e` writes
    `src/<pkg>.egg-info/`, whose content varies by install. Identical
    code must have an identical identity whether or not it is present."""
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    clean = compute_code_identity(tmp_path).src_sha256
    (tmp_path / "src" / "pkg.egg-info").mkdir()
    (tmp_path / "src" / "pkg.egg-info" / "SOURCES.txt").write_text("anything\n", encoding="utf-8")
    (tmp_path / "src" / "pkg" / "__pycache__").mkdir()
    (tmp_path / "src" / "pkg" / "__pycache__" / "a.pyc").write_bytes(b"\x00\x01")
    assert compute_code_identity(tmp_path).src_sha256 == clean


def test_src_hash_is_line_ending_independent(tmp_path: Path) -> None:
    """A Windows checkout (CRLF) and a POSIX checkout (LF) of the same
    commit must hash the same; a real content change must not."""
    lf, crlf, changed = tmp_path / "lf", tmp_path / "crlf", tmp_path / "changed"
    for root, content in ((lf, b"x = 1\ny = 2\n"), (crlf, b"x = 1\r\ny = 2\r\n"),
                          (changed, b"x = 1\ny = 3\n")):
        (root / "src").mkdir(parents=True)
        (root / "src" / "a.py").write_bytes(content)
    assert compute_code_identity(lf).src_sha256 == compute_code_identity(crlf).src_sha256
    assert compute_code_identity(lf).src_sha256 != compute_code_identity(changed).src_sha256
