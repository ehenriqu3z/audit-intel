"""The first connector implementation: a flat-file CSV extract. Later
API connectors (PLAN.md Phase 4) plug in the same way -- a new
`Connector` subclass with its own `pull`, paired with a mapping file,
never a change to engine code.
"""

from __future__ import annotations

import csv
import hashlib
from datetime import UTC, datetime

from auditintel.connectors.base import Connector, PullRequest, PullResult, SourceDescriptor
from auditintel.connectors.mapping import apply_mapping


class CsvConnector(Connector):
    connector_type = "csv"

    def pull(self, request: PullRequest) -> PullResult:
        started_at = datetime.now(UTC)
        raw_bytes = request.file_path.read_bytes()
        source_sha256 = hashlib.sha256(raw_bytes).hexdigest()

        with request.file_path.open(encoding="utf-8", newline="") as handle:
            raw_rows = list(csv.DictReader(handle))

        records = tuple(
            apply_mapping(request.mapping, raw_row, row_index=index, file_path=request.file_path)
            for index, raw_row in enumerate(raw_rows, start=1)
        )

        ended_at = datetime.now(UTC)
        return PullResult(
            records=records,
            source=SourceDescriptor(
                system=request.system,
                connector_type=self.connector_type,
                file_path=str(request.file_path),
                source_sha256=source_sha256,
                filters=request.filters,
            ),
            raw_row_count=len(raw_rows),
            started_at=started_at,
            ended_at=ended_at,
        )
