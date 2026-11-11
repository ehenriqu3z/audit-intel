"""Code identity: what exact code a run executed under (PLAN.md T1.6).

This is the change-management half of evidence -- an auditor re-performing
a run needs to know not just what data went in, but whether the engine
code itself was the clean, tagged, approved version (`production`) or a
working-tree-in-progress (`development`). Git history gives the "what
changed and when"; this module gives the "what exact state did THIS run
see", including a content hash over `src/` independent of git entirely
(so a run is still verifiable even if history were ever unavailable).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CodeIdentity:
    git_head: str | None
    dirty: bool
    src_sha256: str


def _run_git(args: list[str], repo_root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return result.stdout.strip()


def git_head(repo_root: Path) -> str | None:
    """The current HEAD commit SHA, or None if there is no commit yet."""
    return _run_git(["rev-parse", "HEAD"], repo_root)


def is_dirty(repo_root: Path) -> bool:
    """True if this directory (not the whole repo, in case `repo_root` is
    a subdirectory of a larger repo) has uncommitted changes."""
    status = _run_git(["status", "--porcelain", "--", "."], repo_root)
    return bool(status)


def has_tag_at_head(repo_root: Path) -> bool:
    """True if HEAD is exactly a tagged commit."""
    try:
        subprocess.run(
            ["git", "describe", "--tags", "--exact-match", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return True


def _is_source_file(path: Path) -> bool:
    """Source, not build or install output: `__pycache__/` bytecode and
    `*.egg-info/` (written by `pip install -e`, its content varies by
    install) are excluded, so identical code has an identical identity in
    every environment (PHASE1_REPORT.md, finding L-06)."""
    return path.is_file() and not any(
        part == "__pycache__" or part.endswith(".egg-info") for part in path.parts
    )


def _content_hash(path: Path) -> str:
    """SHA-256 of a source file with CRLF normalized to LF, so a Windows
    checkout (`core.autocrlf`) and a POSIX checkout of the same commit
    hash the same. The hash identifies source *content*, not how one
    checkout happened to store its line endings."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def hash_source_tree(src_dir: Path) -> str:
    """A SHA-256 over every source file under `src_dir`, independent of git.

    Deterministic regardless of filesystem iteration order: files are
    hashed individually, paired with their POSIX-style relative path, then
    the sorted list of (path, hash) pairs is itself hashed as JSON.
    """
    entries = [
        (path.relative_to(src_dir).as_posix(), _content_hash(path))
        for path in src_dir.rglob("*")
        if _is_source_file(path)
    ]
    entries.sort(key=lambda entry: entry[0])
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode("utf-8")).hexdigest()


def compute_code_identity(repo_root: Path) -> CodeIdentity:
    return CodeIdentity(
        git_head=git_head(repo_root),
        dirty=is_dirty(repo_root),
        src_sha256=hash_source_tree(repo_root / "src"),
    )


def run_classification(repo_root: Path, code_identity: CodeIdentity) -> str:
    """'production' only when the tree is clean and HEAD has a tag;
    otherwise 'development'. A run with no evidence of change-managed
    release (no tag, or anything uncommitted) is never mislabeled as
    production, even if someone forgets to tag a release."""
    if not code_identity.dirty and has_tag_at_head(repo_root):
        return "production"
    return "development"
