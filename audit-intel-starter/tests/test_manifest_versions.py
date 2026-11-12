"""Tests for versioned manifests (PLAN.md T2.1, Phase 2 exit test 5).

Evidence has to stay verifiable after the code that wrote it changes. These
tests prove three things:

1. Every published schema is kept, unchanged (its content hash is pinned).
2. A run written *before* this phase (a frozen copy of a Phase 1 run under
   `tests/fixtures/legacy_runs/`, no `schema_version` key) and a run written
   now (`schema_version` = the current version) both verify PASS, each against its own schema.
3. A manifest naming a version this engine never published fails verify
   with a clear reason, instead of being checked against a guessed schema.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import typing
from pathlib import Path

import pytest

from auditintel.evidence import (
    MANIFEST_SCHEMA_VERSION,
    PRE_VERSIONING_SCHEMA_VERSION,
    PUBLISHED_SCHEMA_VERSIONS,
    Manifest,
    declared_schema_version,
    generate_manifest_schema,
    manifest_schema_path,
)
from auditintel.evidence.verify import verify_run
from tests.conftest import ReviewedRun, prepare_and_ingest

LEGACY_RUN = (
    Path(__file__).resolve().parent / "fixtures" / "legacy_runs" / "UAR-Q_20261111T161605190441Z"
)
"""A byte-for-byte copy of a reviewed (ingest) run written by the Phase 1
engine (commit 780acc6 era), before manifests carried `schema_version`."""

FROZEN_SCHEMA_SHA256 = {
    "1": "107e0ef6ae4cac35a86d9abc63fa6b2fe61d3573682d762d5c17e4225e236e60",
    "2": "023cdc161e9df6f8ea7b3e831e53663e2110d43fea7dd18bfd7c782f167503d7",
}
"""SHA-256 of each *superseded* published schema, line endings normalized
to LF (git may check JSON out with CRLF on Windows). The current version's
schema is guarded instead by matching the model; it is pinned here when the
next version supersedes it."""


@pytest.fixture(scope="module")
def reviewed(tmp_path_factory: pytest.TempPathFactory) -> ReviewedRun:
    return prepare_and_ingest(tmp_path_factory.mktemp("manifest_versions"))


@pytest.fixture
def current_run_copy(reviewed: ReviewedRun, tmp_path: Path) -> Path:
    copy = tmp_path / reviewed.ingest_run.name
    shutil.copytree(reviewed.ingest_run, copy)
    return copy


@pytest.fixture
def legacy_run_copy(tmp_path: Path) -> Path:
    """Verify only reads, but tests work on a copy so the frozen fixture
    can never be altered by a test."""
    copy = tmp_path / LEGACY_RUN.name
    shutil.copytree(LEGACY_RUN, copy)
    return copy


def _set_manifest_key(run_dir: Path, key: str, value: object) -> None:
    path = run_dir / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest[key] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")


# --- Published schemas --------------------------------------------------------


def test_current_version_is_the_newest_published_one() -> None:
    assert PUBLISHED_SCHEMA_VERSIONS[-1] == MANIFEST_SCHEMA_VERSION
    assert PRE_VERSIONING_SCHEMA_VERSION == PUBLISHED_SCHEMA_VERSIONS[0]
    annotation = Manifest.model_fields["schema_version"].annotation
    assert typing.get_args(annotation) == (MANIFEST_SCHEMA_VERSION,)


def test_every_published_version_has_a_schema_file() -> None:
    for version in PUBLISHED_SCHEMA_VERSIONS:
        assert manifest_schema_path(version).is_file(), version


def test_current_schema_file_matches_the_model() -> None:
    committed = json.loads(manifest_schema_path().read_text(encoding="utf-8"))
    assert committed == generate_manifest_schema()
    assert "schema_version" in committed["required"]


@pytest.mark.parametrize("version", sorted(FROZEN_SCHEMA_SHA256))
def test_superseded_schemas_are_frozen(version: str) -> None:
    """Editing an older schema would change what 'verified against the
    schema it was written with' means for every run of that version."""
    content = manifest_schema_path(version).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == FROZEN_SCHEMA_SHA256[version]


def test_every_superseded_version_is_pinned() -> None:
    assert set(FROZEN_SCHEMA_SHA256) == set(PUBLISHED_SCHEMA_VERSIONS[:-1])


def test_unpublished_schema_path_is_refused() -> None:
    with pytest.raises(ValueError, match="never published"):
        manifest_schema_path("4")


@pytest.mark.parametrize(
    ("manifest", "expected"),
    [
        ({}, ("1", None)),
        ({"schema_version": "1"}, ("1", None)),
        ({"schema_version": "2"}, ("2", None)),
        ({"schema_version": "3"}, ("3", None)),
    ],
)
def test_declared_schema_version_resolves(manifest: dict, expected: tuple) -> None:
    assert declared_schema_version(manifest) == expected


@pytest.mark.parametrize("declared", ["4", "v2", "", 2, None])
def test_declared_schema_version_rejects_unpublished(declared: object) -> None:
    version, reason = declared_schema_version({"schema_version": declared})
    assert version is None
    assert reason is not None and "unknown schema_version" in reason


# --- Exit test 5: runs from before and after this phase both verify ----------


def test_legacy_fixture_predates_schema_versioning() -> None:
    """Guards the fixture itself: it must stay a genuine pre-versioning run."""
    manifest = json.loads((LEGACY_RUN / "manifest.json").read_text(encoding="utf-8"))
    assert "schema_version" not in manifest
    assert manifest["status"] == "PASSED" and manifest["review_ingestion"]


def test_run_written_before_this_phase_verifies(legacy_run_copy: Path) -> None:
    result = verify_run(legacy_run_copy)
    assert result.passed, result.report()
    checks = " | ".join(result.checks_run)
    assert "manifest schema (version 1)" in checks
    assert "16 flags" in checks and "9 review exceptions" in checks


def test_run_written_now_declares_and_verifies_current_version(reviewed: ReviewedRun) -> None:
    manifest = json.loads((reviewed.ingest_run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == MANIFEST_SCHEMA_VERSION
    result = verify_run(reviewed.ingest_run)
    assert result.passed, result.report()
    assert f"manifest schema (version {MANIFEST_SCHEMA_VERSION})" in result.checks_run


# --- Fail closed --------------------------------------------------------------


@pytest.mark.parametrize("declared", ["4", 2])
def test_unknown_schema_version_fails_verify_with_a_clear_reason(
    current_run_copy: Path, declared: object
) -> None:
    _set_manifest_key(current_run_copy, "schema_version", declared)
    result = verify_run(current_run_copy)
    assert not result.passed
    assert result.failures == [
        f"manifest.json declares unknown schema_version {declared!r}; this engine can "
        f"verify only published versions ({', '.join(PUBLISHED_SCHEMA_VERSIONS)})"
    ]


def test_version_1_never_declares_the_field(legacy_run_copy: Path) -> None:
    """Version-1 manifests predate `schema_version`, so declaring "1"
    explicitly is not a valid v1 manifest: the frozen v1 schema rejects it."""
    _set_manifest_key(legacy_run_copy, "schema_version", "1")
    result = verify_run(legacy_run_copy)
    assert not result.passed
    assert any(
        "schema version 1" in f and "schema_version" in f for f in result.failures
    ), result.report()


def test_legacy_manifest_still_fails_on_its_own_schema(legacy_run_copy: Path) -> None:
    """Version 1 is validated strictly, not waved through."""
    path = legacy_run_copy / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    del manifest["config_sha256"]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_run(legacy_run_copy)
    assert not result.passed
    assert any("schema version 1" in f and "config_sha256" in f for f in result.failures)
