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
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from auditintel.connectors import PullResult
from auditintel.evidence.code_identity import compute_code_identity, run_classification
from auditintel.evidence.manifest import (
    MANIFEST_SCHEMA_VERSION,
    CodeIdentityRecord,
    CustomizationEvidence,
    DecisionLabelRecord,
    DisabledRuleRecord,
    FlagsEvidence,
    Manifest,
    ReferenceDataHashes,
    ReviewIngestionEvidence,
    ReviewPopulationEvidence,
    RoutingStepRecord,
    SourceEvidence,
)
from auditintel.evidence.run_log import RunLog
from auditintel.evidence.snapshot import write_snapshot
from auditintel.model import (
    ControlConfig,
    Entitlement,
    ensure_reference_data_effective,
    load_reference_data_metadata,
    metadata_path_for,
)
from auditintel.review import (
    CoverageRow,
    RemediationRow,
    ReviewException,
    ReviewItem,
    write_remediation_csv,
    write_review_coverage_csv,
    write_review_exceptions_csv,
    write_review_population_csv,
    write_reviewer_packets,
)
from auditintel.rules import Flag, get_rule_pack, write_flags_csv, write_flags_parquet


def customization_evidence(config: ControlConfig) -> CustomizationEvidence:
    """State every client customization the run applies (PLAN.md T2.3):
    the effective rule settings, per-rule overrides, which rules ran and
    which were disabled (with rationale), the decision labels and the
    reviewer routing. Derived from the validated config, so it says exactly
    what the run used."""
    pack = get_rule_pack(config.rule_pack)
    disabled = config.disabled_rules()
    settings = pack.resolve_settings(
        config.rule_params, config.rule_overrides(), disabled=frozenset(disabled)
    )
    return CustomizationEvidence(
        rule_settings=settings.model_dump(mode="json"),
        rule_overrides=config.rule_overrides(),
        rules_enabled=sorted(set(pack.rules) - set(disabled)),
        rules_disabled=[
            DisabledRuleRecord(rule_id=rule_id, rationale=" ".join(rationale.split()))
            for rule_id, rationale in sorted(disabled.items())
        ],
        decision_labels=[
            DecisionLabelRecord(label=label.label, outcome=label.outcome)
            for label in config.decision_labels
        ],
        reviewer_routing=[
            RoutingStepRecord(strategy=step.strategy, field=step.field, reference=step.reference)
            for step in config.reviewer_routing
        ],
    )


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


INPUTS_DIR = "inputs"
"""Copies of every configuration and reference-data file the run read,
taken at run start. Re-performance (`auditintel verify`) reads these, not
the mutable working-tree originals, so a run directory is self-contained
evidence: an auditor can re-perform it after the config or registers have
moved on to a later version."""

REVIEW_PACKETS_DIR = "review_packets"

UNHASHED_RUN_FILES = frozenset({"manifest.json", "run_log.jsonl"})
"""The only files in a run directory not covered by `Manifest.artifacts`:
the manifest cannot contain its own hash, and the run log carries
wall-clock timestamps and is appended to after the manifest is written."""


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hash_file_or_none(path: Path) -> str | None:
    """For `finalize` only: a FAILED run must still get a manifest even
    when the input it failed on cannot be read (finding M-01). `None`
    records "could not be hashed". Verify never accepts a FAILED run."""
    return _hash_file(path) if path.is_file() else None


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
    flags_evidence: FlagsEvidence | None = field(default=None)
    review_population_evidence: ReviewPopulationEvidence | None = field(default=None)
    review_ingestion_evidence: ReviewIngestionEvidence | None = field(default=None)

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
        ctx = cls(
            run_id=run_id,
            run_dir=run_dir,
            repo_root=repo_root,
            control_config=control_config,
            config_path=config_path,
            run_log=run_log,
        )
        try:
            ctx._copy_configuration_inputs()
        except Exception as exc:
            # Finding M-01: a failure here used to leave a run directory
            # with no manifest and a log ending in `start_run PASSED`.
            ctx.run_log.log("copy_inputs", "FAILED", reason=str(exc))
            ctx.finalize(status="FAILED", failure_reason=f"copying run inputs failed: {exc}")
            raise
        return ctx

    def _copy_configuration_inputs(self) -> None:
        """Copy the control config, every mapping and every reference-data
        file (with its approval sidecar) into `inputs/`, byte for byte.

        Copied, not re-serialized: the copy's SHA-256 must equal the hash
        of the original recorded elsewhere in the manifest
        (`config_sha256`, `mapping_sha256`, `reference_data_sha256`), so
        `verify` can prove the copy is exactly what the run used.
        """
        inputs_dir = self.run_dir / INPUTS_DIR
        (inputs_dir / "mappings").mkdir(parents=True)
        (inputs_dir / "reference").mkdir()
        shutil.copyfile(self.config_path, inputs_dir / "control_config.yaml")
        for population in self.control_config.populations:
            source = self.repo_root / population.mapping
            shutil.copyfile(source, inputs_dir / "mappings" / source.name)
        for _, rel_path in self._reference_data_paths():
            data_path = self.repo_root / rel_path
            meta_path = metadata_path_for(data_path)
            shutil.copyfile(data_path, inputs_dir / "reference" / data_path.name)
            shutil.copyfile(meta_path, inputs_dir / "reference" / meta_path.name)
        self.run_log.log("copy_inputs", "PASSED", inputs_dir=INPUTS_DIR)

    def check_reference_data(self) -> None:
        """Fail the run closed unless every reference-data file (register,
        catalog, map) has approval metadata in force on `as_of_date`
        (attribute A12). Called first in a run, before any population is
        read, so no determination is ever made on reference data nobody
        currently stands behind. Each file's approval is logged."""
        as_of_date = self.control_config.as_of_date
        for name, rel_path in self._reference_data_paths():
            metadata = load_reference_data_metadata(self.repo_root / rel_path)
            try:
                ensure_reference_data_effective(metadata, as_of_date)
            except ValueError as exc:
                self.run_log.log("check_reference_data", "FAILED", name=name, reason=str(exc))
                raise ValueError(f"reference data {name} ({rel_path}): {exc}") from exc
            self.run_log.log(
                "check_reference_data", "PASSED", name=name, version=metadata.version,
                approved_by=metadata.approved_by, approved_on=metadata.approved_on.isoformat(),
                effective_through=metadata.effective_through.isoformat(),
            )

    def add_input_file(self, *, source: Path, name: str) -> None:
        """Copy one run-time input file (e.g. the reviewer decision file)
        into `inputs/` byte for byte, so re-performance reads exactly what
        decision ingestion read, not whatever the source path holds later."""
        destination = self.run_dir / INPUTS_DIR / name
        if destination.exists():
            raise FileExistsError(f"input already recorded for this run: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        self.run_log.log(
            "copy_input", "PASSED", name=name, sha256=_hash_file(destination)
        )

    def add_follow_up_snapshot(
        self, *, system: str, records: list[BaseModel], record_model: type[BaseModel]
    ) -> None:
        """Snapshot one system's follow-up (P2) extract, the population
        remediation is verified against (PLAN.md T1.10). Without it, a
        `remediated` status in `remediation.csv` could not be re-performed
        from the run directory alone."""
        path = self.run_dir / "snapshots" / "follow_up" / f"{system}.parquet"
        snapshot = write_snapshot(records, record_model, path)
        self.run_log.log(
            "write_follow_up_snapshot", "PASSED", system=system, sha256=snapshot.sha256
        )

    def add_source(
        self,
        *,
        pull_result: PullResult,
        control_total: int,
        record_model: type[BaseModel],
        source_path: str | None = None,
        control_total_file: str | None = None,
        control_total_key: str | None = None,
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
                file_path=source_path or str(pull_result.source.file_path),
                source_sha256=pull_result.source.source_sha256,
                raw_row_count=pull_result.raw_row_count,
                snapshot_sha256=snapshot.sha256,
                control_total=control_total,
                control_total_file=control_total_file,
                control_total_key=control_total_key,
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

    def add_flags(
        self,
        *,
        flags: list[Flag],
        rule_pack: str,
        rule_pack_version: str,
        entitlements_p0: dict[str, list[Entitlement]],
        entitlements_p1: dict[str, list[Entitlement]],
    ) -> None:
        """Write `flags.csv`/`flags.parquet` and record their hashes,
        rule pack and version -- a run that only extracted and snapshotted
        has no flags yet, so this is optional, unlike `add_source`.

        Also snapshots, per system, the entitlement exports rule evaluation
        read (`snapshots/<system>_entitlements_<period>.parquet`), so
        re-performance (T1.11) has tamper-evident evidence to re-check
        against, not a fresh read of the mutable source file.
        """
        csv_path = self.run_dir / "flags.csv"
        parquet_path = self.run_dir / "flags.parquet"
        write_flags_csv(csv_path, flags)
        parquet_result = write_flags_parquet(parquet_path, flags)

        entitlement_snapshots: dict[str, str] = {}
        for period, by_system in (("p0", entitlements_p0), ("p1", entitlements_p1)):
            for system in sorted(by_system):
                rel_path = f"snapshots/{system}_entitlements_{period}.parquet"
                snapshot = write_snapshot(by_system[system], Entitlement, self.run_dir / rel_path)
                entitlement_snapshots[rel_path] = snapshot.sha256

        self.flags_evidence = FlagsEvidence(
            rule_pack=rule_pack,
            rule_pack_version=rule_pack_version,
            flag_count=len(flags),
            flags_csv_sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest(),
            flags_parquet_sha256=parquet_result.sha256,
            entitlement_snapshots_sha256=entitlement_snapshots,
        )
        self.run_log.log("evaluate_rules", "PASSED", flag_count=len(flags), rule_pack=rule_pack)

    def add_review_population(self, *, items: list[ReviewItem]) -> None:
        """Write `review_population.csv`, record its hash, and write one
        packet per reviewer under `review_packets/`, each row citing that
        hash (PLAN.md T1.14.1). Reviewers decide on packets; their decisions
        must cite the same hash to be ingested."""
        path = self.run_dir / "review_population.csv"
        write_review_population_csv(path, items)
        population_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        packets = write_reviewer_packets(
            self.run_dir / REVIEW_PACKETS_DIR, items, review_population_sha256=population_sha256
        )
        self.review_population_evidence = ReviewPopulationEvidence(
            item_count=len(items),
            review_population_csv_sha256=population_sha256,
            packet_count=len(packets),
        )
        self.run_log.log(
            "build_review_population", "PASSED", item_count=len(items),
            packet_count=len(packets), review_population_sha256=population_sha256,
        )

    def add_review_ingestion(
        self,
        *,
        coverage: list[CoverageRow],
        exceptions: list[ReviewException],
        remediation: list[RemediationRow],
        decisions_bound_to: str | None = None,
    ) -> None:
        """Write `review_coverage.csv`, `review_exceptions.csv` and
        `remediation.csv`, and record their hashes (PLAN.md T1.10)."""
        coverage_path = self.run_dir / "review_coverage.csv"
        exceptions_path = self.run_dir / "review_exceptions.csv"
        remediation_path = self.run_dir / "remediation.csv"
        write_review_coverage_csv(coverage_path, coverage)
        write_review_exceptions_csv(exceptions_path, exceptions)
        write_remediation_csv(remediation_path, remediation)
        self.review_ingestion_evidence = ReviewIngestionEvidence(
            coverage_count=len(coverage),
            exception_count=len(exceptions),
            remediation_count=len(remediation),
            review_coverage_csv_sha256=hashlib.sha256(coverage_path.read_bytes()).hexdigest(),
            review_exceptions_csv_sha256=hashlib.sha256(exceptions_path.read_bytes()).hexdigest(),
            remediation_csv_sha256=hashlib.sha256(remediation_path.read_bytes()).hexdigest(),
            decisions_bound_to=decisions_bound_to,
        )
        self.run_log.log(
            "ingest_decisions",
            "PASSED",
            coverage_count=len(coverage),
            exception_count=len(exceptions),
        )

    def finalize(
        self, *, status: Literal["PASSED", "FAILED"], failure_reason: str | None = None
    ) -> Manifest:
        code_identity = compute_code_identity(self.repo_root)
        manifest = Manifest(
            schema_version=MANIFEST_SCHEMA_VERSION,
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
            customization=customization_evidence(self.control_config),
            sources=self.sources,
            flags=self.flags_evidence,
            review_population=self.review_population_evidence,
            review_ingestion=self.review_ingestion_evidence,
            artifacts=self._artifact_hashes(),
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
        return {
            rel_path: _hash_file_or_none(self.repo_root / rel_path) for rel_path in mapping_paths
        }

    def _artifact_hashes(self) -> dict[str, str]:
        """SHA-256 of every file in the run directory except
        `UNHASHED_RUN_FILES`, keyed by POSIX relative path, sorted."""
        hashes = {}
        for path in sorted(self.run_dir.rglob("*")):
            if not path.is_file():
                continue
            rel_path = path.relative_to(self.run_dir).as_posix()
            if rel_path in UNHASHED_RUN_FILES:
                continue
            hashes[rel_path] = _hash_file(path)
        return hashes

    def _reference_data_paths(self) -> tuple[tuple[str, str], ...]:
        """Every reference-data file the control config lists, by name,
        sorted. The config has already checked the names against the rule
        pack and the review stage (PLAN.md T2.2), so this names none."""
        return tuple(sorted(self.control_config.reference_data.items()))

    def _reference_data_hashes(self) -> dict[str, ReferenceDataHashes]:
        hashes = {}
        for name, rel_path in self._reference_data_paths():
            data_path = self.repo_root / rel_path
            meta_path = metadata_path_for(data_path)
            hashes[name] = ReferenceDataHashes(
                data_sha256=_hash_file_or_none(data_path),
                metadata_sha256=_hash_file_or_none(meta_path),
            )
        return hashes
