"""The Connector adapter: one abstract interface any source system plugs
into by providing a connector implementation plus a mapping file, never a
code change (CLAUDE.md: 'a connector plus mapping file into the common
model' is what keeps the engine system-agnostic).

`PullResult` is deliberately richer than just "the records" -- an auditor
re-performing extraction needs to know exactly what was pulled, from
where, under what filters, and when, independent of the records
themselves.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from auditintel.model import ScopingFilter


@dataclass(frozen=True)
class SourceDescriptor:
    """What was pulled, from where, and under what configured scoping --
    the provenance half of IPE completeness and accuracy evidence."""

    system: str
    connector_type: str
    file_path: str
    source_sha256: str
    filters: tuple[ScopingFilter, ...] = ()


@dataclass(frozen=True)
class PullRequest:
    """One connector invocation: pull one system's extract for one period
    using one mapping. Deliberately does not reference `ControlConfig`
    directly -- a population config has three period paths, but one pull
    is always for exactly one of them."""

    system: str
    file_path: Path
    mapping: Any  # auditintel.connectors.mapping.Mapping (avoids a cyclic import)
    filters: tuple[ScopingFilter, ...] = ()


@dataclass(frozen=True)
class PullResult:
    """Everything one connector invocation produced: the normalized
    common-model records, their provenance, and timing."""

    records: tuple[Any, ...]
    source: SourceDescriptor
    raw_row_count: int
    started_at: datetime
    ended_at: datetime


class Connector(ABC):
    """Base class every source-system connector implements. Scoping
    filters are recorded on the result for provenance only -- applying
    them and logging exclusions is the engine's job (PLAN.md T1.7), not
    the connector's.
    """

    connector_type: str

    @abstractmethod
    def pull(self, request: PullRequest) -> PullResult:
        """Read one source file and return its records normalized into
        the common model, per `request.mapping`. Must fail closed (raise)
        on any value the mapping cannot resolve -- never guess or default.
        """
        raise NotImplementedError
