"""Snapshots, hashing, manifest, run log and verification: the tamper-evident
evidence layer an external auditor re-performs against. See PLAN.md T1.6, T1.11.

`verify_run` lives in `auditintel.evidence.verify` and is not re-exported
here: it imports `auditintel.reperform` (DuckDB), and the run-writing path
should not have to load the re-performance stack to write evidence."""

from auditintel.evidence.code_identity import (
    CodeIdentity,
    compute_code_identity,
    git_head,
    has_tag_at_head,
    hash_source_tree,
    is_dirty,
    run_classification,
)
from auditintel.evidence.manifest import (
    CodeIdentityRecord,
    FlagsEvidence,
    Manifest,
    ReferenceDataHashes,
    ReviewIngestionEvidence,
    ReviewPopulationEvidence,
    SourceEvidence,
    generate_manifest_schema,
    manifest_schema_path,
)
from auditintel.evidence.run import (
    INPUTS_DIR,
    REVIEW_PACKETS_DIR,
    RunContext,
    create_run_directory,
    generate_run_id,
)
from auditintel.evidence.run_log import RunLog
from auditintel.evidence.snapshot import SnapshotResult, write_snapshot

__all__ = [
    "INPUTS_DIR",
    "REVIEW_PACKETS_DIR",
    "CodeIdentity",
    "CodeIdentityRecord",
    "FlagsEvidence",
    "Manifest",
    "ReferenceDataHashes",
    "ReviewIngestionEvidence",
    "ReviewPopulationEvidence",
    "RunContext",
    "RunLog",
    "SnapshotResult",
    "SourceEvidence",
    "compute_code_identity",
    "create_run_directory",
    "generate_manifest_schema",
    "generate_run_id",
    "git_head",
    "has_tag_at_head",
    "hash_source_tree",
    "is_dirty",
    "manifest_schema_path",
    "run_classification",
    "write_snapshot",
]
