"""`run_log.jsonl`: a timestamped, append-only record of every step a run
took, including failures (PLAN.md T1.6). Wall-clock timestamps belong
here -- and only here, plus `manifest.json` -- per CLAUDE.md rule 4;
nowhere else in the engine's output may a timestamp appear.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class RunLog:
    """Appends one JSON object per line to `path`. Never overwrites: each
    call to `log` adds an event, so a failed run's log shows exactly how
    far it got before failing.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, step: str, status: str, **detail: Any) -> None:
        event = {
            "timestamp": datetime.now(UTC).isoformat(),
            "step": step,
            "status": status,
            **detail,
        }
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(event, sort_keys=True, default=str) + "\n")

    def read_events(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
