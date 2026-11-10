"""Connector base class and implementations that pull a population from a
source system into the common model. See PLAN.md T1.5."""

from auditintel.connectors.base import Connector, PullRequest, PullResult, SourceDescriptor
from auditintel.connectors.csv_connector import CsvConnector
from auditintel.connectors.mapping import (
    Mapping,
    MappingError,
    apply_mapping,
    build_coverage_report,
    load_mapping,
)

__all__ = [
    "Connector",
    "CsvConnector",
    "Mapping",
    "MappingError",
    "PullRequest",
    "PullResult",
    "SourceDescriptor",
    "apply_mapping",
    "build_coverage_report",
    "load_mapping",
]
