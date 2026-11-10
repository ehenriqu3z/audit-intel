"""The run manifest (PLAN.md T1.6): one JSON file tying together every
hash, every source, and the exact code and environment a run executed
under. `manifest.schema.json` (generated from `Manifest` itself, see
`generate_manifest_schema`) lets an auditor -- or `tests/test_manifest.py`
-- validate a manifest with a completely independent tool (`jsonschema`),
not just by re-parsing it with the same pydantic model that wrote it.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CodeIdentityRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    git_head: str | None
    dirty: bool
    src_sha256: str


class ReferenceDataHashes(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    data_sha256: str
    metadata_sha256: str


class SourceEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    connector_type: str
    file_path: str
    source_sha256: str
    raw_row_count: int
    snapshot_sha256: str
    control_total: int
    filters: list[dict[str, Any]] = Field(default_factory=list)


class Manifest(BaseModel):
    """One run's complete evidence manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    control_id: str
    control_version: str
    as_of_date: date
    config_sha256: str
    mapping_sha256: dict[str, str]
    reference_data_sha256: dict[str, ReferenceDataHashes]
    code_identity: CodeIdentityRecord
    requirements_lock_sha256: str
    python_version: str
    sources: list[SourceEvidence] = Field(default_factory=list)
    status: Literal["PASSED", "FAILED"]
    run_classification: Literal["production", "development"]
    failure_reason: str | None = None


def generate_manifest_schema() -> dict[str, Any]:
    """The JSON Schema for `Manifest`, generated from the model itself so
    it can never drift from what the model actually accepts."""
    return Manifest.model_json_schema()


def manifest_schema_path() -> Path:
    return Path(__file__).resolve().parent / "manifest.schema.json"
