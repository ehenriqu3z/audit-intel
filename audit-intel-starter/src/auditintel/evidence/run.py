"""Run orchestration: create a run directory (refusing to overwrite one
that exists), accumulate snapshot evidence, and write the final manifest
and log -- PASSED or FAILED (PLAN.md T1.6).

Failed runs are never deleted. `finalize` can be called with
`status="FAILED"` on a run that got partway through `add_source` calls;
whatever snapshots and log entries already exist stay on disk exactly as
they are, alongside a manifest that says so.
"""

from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from auditintel.connectors import PullResult
from auditintel.evidence.code_identity import compute_code_identity, run_classification
from auditintel.evidence.manifest import (
    CodeIdentityRecord,
    Manifest,
    ReferenceDataHashes,
    SourceEvidence,
)
from auditintel.evidence.run_log import RunLog
from auditintel.evidence.snapshot import write_snapshot
from auditintel.model import ControlConfig, metadata_path_for


def generate_run_id(control_id: str) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    return f"{control_id}_{timestamp}Z"


def create_run_directory(runs_dir: Path, run_id: str) -> Path:
    """Create `runs_dir/run_id/` and its `snapshots/` subdirectory.

    Raises `FileExistsError` if the run directory already exists -- a run
    ID is never reused, and evidence is never overwritten in place.
    """
    run_dir = runs_dir / run_id
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise FileExistsError(
            f"run directory already exists, refusing to overwrite: {run_dir}"
        ) from exc
    (run_dir / "snapshots").mkdir()
    return run_dir


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, data: dict) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


@dataclass
class RunContext:
    """One run in progress: the directory it owns, the log it's writing
    to, and the source evidence accumulated so far."""

    run_id: str
    run_dir: Path
    repo_root: Path
    control_config: ControlConfig
    config_path: Path
    run_log: RunLog
    sources: list[SourceEvidence] = field(default_factory=list)

    @classmethod
    def start(
        cls,
        *,
        runs_dir: Path,
        repo_root: Path,
        control_config: ControlConfig,
        config_path: Path,
        run_id: str | None = None,
    ) -> RunContext:
        run_id = run_id or generate_run_id(control_config.control_id)
        run_dir = create_run_directory(runs_dir, run_id)
        run_log = RunLog(run_dir / "run_log.jsonl")
        run_log.log("start_run", "PASSED", run_id=run_id, control_id=control_config.control_id)
        return cls(
            run_id=run_id,
            run_dir=run_dir,
            repo_root=repo_root,
            control_config=control_config,
            config_path=config_path,
            run_log=run_log,
        )

    def add_source(
        self, *, pull_result: PullResult, control_total: int, record_model: type[BaseModel]
    ) -> None:
        """Write a deterministic snapshot for one pulled system and record
        its evidence. Snapshot writing happens here, not in the connector,
        so a connector never needs to know about run directories."""
        snapshot_path = self.run_dir / "snapshots" / f"{pull_result.source.system}.parquet"
        snapshot = write_snapshot(list(pull_result.records), record_model, snapshot_path)
        self.sources.append(
            SourceEvidence(
                system=pull_result.source.system,
                connector_type=pull_result.source.connector_type,
                file_path=pull_result.source.file_path,
                source_sha256=pull_result.source.source_sha256,
                raw_row_count=pull_result.raw_row_count,
                snapshot_sha256=snapshot.sha256,
                control_total=control_total,
                filters=[f.model_dump(mode="json") for f in pull_result.source.filters],
            )
        )
        self.run_log.log(
            "write_snapshot",
            "PASSED",
            system=pull_result.source.system,
            raw_row_count=pull_result.raw_row_count,
            snapshot_sha256=snapshot.sha256,
        )

    def finalize(
        self, *, status: Literal["PASSED", "FAILED"], failure_reason: str | None = None
    ) -> Manifest:
        code_identity = compute_code_identity(self.repo_root)
        manifest = Manifest(
            run_id=self.run_id,
            control_id=self.control_config.control_id,
            control_version=self.control_config.control_version,
            as_of_date=self.control_config.as_of_date,
            config_sha256=_hash_file(self.config_path),
            mapping_sha256=self._mapping_hashes(),
            reference_data_sha256=self._reference_data_hashes(),
            code_identity=CodeIdentityRecord(
                git_head=code_identity.git_head,
                dirty=code_identity.dirty,
                src_sha256=code_identity.src_sha256,
            ),
            requirements_lock_sha256=_hash_file(self.repo_root / "requirements.lock"),
            python_version=platform.python_version(),
            sources=self.sources,
            status=status,
            run_classification=run_classification(self.repo_root, code_identity),
            failure_reason=failure_reason,
        )
        _write_json(self.run_dir / "manifest.json", manifest.model_dump(mode="json"))
        self.run_log.log("finalize", status, failure_reason=failure_reason)
        return manifest

    def _mapping_hashes(self) -> dict[str, str]:
        mapping_paths = sorted(
            {population.mapping for population in self.control_config.populations}
        )
        return {rel_path: _hash_file(self.repo_root / rel_path) for rel_path in mapping_paths}

    def _reference_data_hashes(self) -> dict[str, ReferenceDataHashes]:
        reference_data = self.control_config.reference_data
        named_paths = (
            ("service_account_register", reference_data.service_account_register),
            ("privileged_catalog", reference_data.privileged_catalog),
            ("department_entitlement_map", reference_data.department_entitlement_map),
            ("application_owner_map", reference_data.application_owner_map),
        )
        hashes = {}
        for name, rel_path in named_paths:
            data_path = self.repo_root / rel_path
            meta_path = metadata_path_for(data_path)
            hashes[name] = ReferenceDataHashes(
                data_sha256=_hash_file(data_path), metadata_sha256=_hash_file(meta_path)
            )
        return hashes
