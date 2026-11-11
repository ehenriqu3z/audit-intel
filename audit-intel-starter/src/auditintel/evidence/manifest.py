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

    data_sha256: str | None
    metadata_sha256: str | None
    """None only in a FAILED run's manifest, when the file could not be
    read (the failure recorded in `failure_reason`)."""


class SourceEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    connector_type: str
    file_path: str
    source_sha256: str
    raw_row_count: int
    snapshot_sha256: str
    control_total: int
    control_total_file: str | None = None
    """Run-relative path of the copied control-total file the total was
    read from (finding M-02), so the independent source can be re-examined."""
    control_total_key: str | None = None
    filters: list[dict[str, Any]] = Field(default_factory=list)


class FlagsEvidence(BaseModel):
    """Hashes of the rule pack's output (PLAN.md T1.8) -- None until a run
    has actually evaluated rules; a run that only extracts and snapshots
    has no flags yet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_pack: str
    rule_pack_version: str
    flag_count: int
    flags_csv_sha256: str
    flags_parquet_sha256: str
    entitlement_snapshots_sha256: dict[str, str] = Field(default_factory=dict)
    """Run-relative path -> SHA-256 of each entitlement snapshot rule
    evaluation read (`snapshots/<system>_entitlements_<period>.parquet`),
    so re-performance (T1.11) reads tamper-evident evidence rather than
    the mutable source files."""


class ReviewPopulationEvidence(BaseModel):
    """Hash of the review population (PLAN.md T1.9) -- None until a run
    has built one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_count: int
    review_population_csv_sha256: str
    packet_count: int = 0
    """Per-reviewer packets under `review_packets/`, each row citing
    `review_population_csv_sha256` (PLAN.md T1.14.1)."""


class ReviewIngestionEvidence(BaseModel):
    """Hashes of decision ingestion's output (PLAN.md T1.10) -- coverage,
    exceptions and remediation. None until a run has ingested decisions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    coverage_count: int
    exception_count: int
    remediation_count: int
    review_coverage_csv_sha256: str
    review_exceptions_csv_sha256: str
    remediation_csv_sha256: str
    decisions_bound_to: str | None = None
    """The review-population SHA-256 every ingested decision cited, checked
    equal to this run's `review_population_csv_sha256` before ingestion
    (PLAN.md T1.14.1)."""


class Manifest(BaseModel):
    """One run's complete evidence manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    control_id: str
    control_version: str
    as_of_date: date
    config_sha256: str
    mapping_sha256: dict[str, str | None]
    reference_data_sha256: dict[str, ReferenceDataHashes]
    code_identity: CodeIdentityRecord
    requirements_lock_sha256: str
    python_version: str
    sources: list[SourceEvidence] = Field(default_factory=list)
    flags: FlagsEvidence | None = None
    review_population: ReviewPopulationEvidence | None = None
    review_ingestion: ReviewIngestionEvidence | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    """SHA-256 of every file in the run directory except `manifest.json`
    itself and `run_log.jsonl` (which carries wall-clock timestamps and is
    appended after the manifest is written), keyed by POSIX path relative
    to the run directory. This is what `auditintel verify` recomputes
    (PLAN.md T1.11): a single map covering every artifact, including the
    copied-in inputs under `inputs/`, so no evidence file can sit in a run
    directory unhashed and an added or deleted file is as visible as an
    edited one."""
    status: Literal["PASSED", "FAILED"]
    run_classification: Literal["production", "development"]
    failure_reason: str | None = None


def generate_manifest_schema() -> dict[str, Any]:
    """The JSON Schema for `Manifest`, generated from the model itself so
    it can never drift from what the model actually accepts."""
    return Manifest.model_json_schema()


def manifest_schema_path() -> Path:
    return Path(__file__).resolve().parent / "manifest.schema.json"
