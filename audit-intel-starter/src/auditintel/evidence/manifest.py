"""The run manifest (PLAN.md T1.6): one JSON file tying together every
hash, every source, and the exact code and environment a run executed
under. The JSON Schema for the current version (generated from `Manifest`
itself, see `generate_manifest_schema`) lets an auditor -- or the tests --
validate a manifest with a completely independent tool (`jsonschema`),
not just by re-parsing it with the same pydantic model that wrote it.

Schema versions (PLAN.md T2.1). Evidence must stay verifiable after the
code that wrote it has changed, so every published schema is kept,
unchanged, under `manifest_schemas/manifest.v<N>.schema.json`, and
`auditintel verify` validates a run against the version it was written
with:

- **Version 1** is the Phase 1 manifest. It predates the field, so a
  manifest with *no* `schema_version` key is version 1. That is a rule,
  not a fallback: the v1 schema forbids any property it does not list, so
  only a manifest of exactly the Phase 1 shape passes it.
- **Version 2** adds `schema_version` itself (required, `"2"`).
- **Version 3** adds `customization` (required): the client-specific
  settings the run applied -- effective rule settings, per-rule overrides,
  enabled and disabled rules (with rationale), decision labels and
  reviewer routing (PLAN.md T2.3).

A declared version this engine has not published fails verify. A new
version is published by bumping `MANIFEST_SCHEMA_VERSION`, writing the new
schema file, and never editing an older one.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MANIFEST_SCHEMA_VERSION = "3"
"""The schema version this engine writes. Must equal the `Literal` on
`Manifest.schema_version` (checked by a test)."""

PRE_VERSIONING_SCHEMA_VERSION = "1"
"""The version of a manifest that has no `schema_version` key (Phase 1)."""

PUBLISHED_SCHEMA_VERSIONS: tuple[str, ...] = ("1", "2", "3")
"""Every manifest schema version ever published, oldest first. Append
only; each has a frozen file under `manifest_schemas/`."""

MANIFEST_SCHEMAS_DIR = Path(__file__).resolve().parent / "manifest_schemas"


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


class DisabledRuleRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    rationale: str


class DecisionLabelRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    outcome: str


class RoutingStepRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    strategy: str
    field: str | None = None
    reference: str | None = None


class CustomizationEvidence(BaseModel):
    """How this control differs from the rule pack's and engine's
    defaults, stated outright (PLAN.md T2.3) rather than left for a reader
    to diff out of `inputs/control_config.yaml`. `auditintel verify`
    re-derives it from the copied config and fails on any disagreement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_settings: dict[str, Any]
    """The effective settings every enabled rule ran with: `rule_params`
    plus per-rule overrides, after validation by the pack's settings model."""
    rule_overrides: dict[str, dict[str, Any]]
    """Rule ID to the parameters the control overrides for that rule."""
    rules_enabled: list[str]
    rules_disabled: list[DisabledRuleRecord]
    decision_labels: list[DecisionLabelRecord]
    reviewer_routing: list[RoutingStepRecord]


class Manifest(BaseModel):
    """One run's complete evidence manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["3"]
    """Which published manifest schema this file follows (PLAN.md T2.1)."""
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
    customization: CustomizationEvidence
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
    """The JSON Schema for `Manifest` (the current version), generated from
    the model itself so it can never drift from what the model accepts."""
    return Manifest.model_json_schema()


def manifest_schema_path(version: str = MANIFEST_SCHEMA_VERSION) -> Path:
    """The frozen schema file for one published version. An unpublished
    version raises rather than returning a path to a file that is not
    there, or to a different version's schema."""
    if version not in PUBLISHED_SCHEMA_VERSIONS:
        raise ValueError(
            f"manifest schema version {version!r} was never published "
            f"(published: {', '.join(PUBLISHED_SCHEMA_VERSIONS)})"
        )
    return MANIFEST_SCHEMAS_DIR / f"manifest.v{version}.schema.json"


def declared_schema_version(manifest: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return `(version, None)` for the schema a manifest must be validated
    against, or `(None, reason)` if it names one this engine never published.

    A missing key means version 1 (see the module docstring). Anything
    else must be a published version string exactly: `2` (a number), `"v2"`
    and `"3"` all fail, because guessing which schema a manifest meant
    would let the wrong one pass it."""
    if "schema_version" not in manifest:
        return PRE_VERSIONING_SCHEMA_VERSION, None
    declared = manifest["schema_version"]
    if isinstance(declared, str) and declared in PUBLISHED_SCHEMA_VERSIONS:
        return declared, None
    return None, (
        f"manifest.json declares unknown schema_version {declared!r}; this engine can "
        f"verify only published versions ({', '.join(PUBLISHED_SCHEMA_VERSIONS)})"
    )
