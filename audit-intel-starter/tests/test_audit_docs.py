"""Tests over the audit design documents (PLAN.md T1.2).

These are "audit-first" documents: the control narrative, risk-control
matrix, attribute matrix, test program and limitations are written before
any control logic exists. This test proves the documents are structurally
complete and internally consistent -- every risk traces to a defined
attribute, and every attribute has a test reference -- so later tasks have
a real contract to build against rather than prose that can silently drift.
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS_AUDIT = Path(__file__).resolve().parents[1] / "docs" / "audit"

REQUIRED_SECTIONS = {
    "control-narrative.md": [
        "Control Objective",
        "Frequency and Control Owner",
        "In-Scope Systems and Authoritative Source",
        "Review Population",
        "Reviewer Assignment",
        "Investigation Criteria",
        "Review Window, Remediation SLA and Escalation",
        "Evidence Retained",
    ],
    "risk-control-matrix.md": [
        "Purpose",
        "Risk Categories",
        "Risk-Control Matrix",
    ],
    "attribute-matrix.md": [
        "Purpose",
        "How to Read This Matrix",
        "Attribute Matrix",
    ],
    "test-program.md": [
        "Purpose and Scope",
        "Walkthrough Procedures",
        "Design Assessment",
        "IPE Completeness and Accuracy Testing",
        "Re-performance Testing",
        "ITGC Testing: Change Management",
        "ITGC Testing: Logical Access",
        "ITGC Testing: Operations",
        "Sample Sizes",
    ],
    "limitations.md": [
        "Purpose",
        "Not Yet Covered",
        "Planned Resolution",
    ],
}


def _headings(text: str) -> set[str]:
    """Return the set of level-2 ('## ') heading texts in a markdown doc."""
    return {
        line.removeprefix("## ").strip() for line in text.splitlines() if line.startswith("## ")
    }


def _doc_text(filename: str) -> str:
    path = DOCS_AUDIT / filename
    assert path.exists(), f"missing required audit doc: {path}"
    return path.read_text(encoding="utf-8")


def _table_rows(text: str, id_prefix: str) -> list[list[str]]:
    """Parse markdown pipe-table rows whose first cell starts with id_prefix.

    Returns each row as a list of stripped cell strings, skipping the
    leading/trailing empty cells produced by a line starting and ending
    with '|'.
    """
    rows = []
    pattern = re.compile(rf"^\|\s*{id_prefix}\d+\s*\|")
    for line in text.splitlines():
        if pattern.match(line):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            rows.append(cells)
    return rows


def test_all_audit_docs_exist_with_required_sections() -> None:
    """Every required audit doc exists and has every one of its required headings."""
    for filename, required in REQUIRED_SECTIONS.items():
        text = _doc_text(filename)
        found = _headings(text)
        missing = [section for section in required if section not in found]
        assert not missing, f"{filename} is missing required section(s): {missing}"


def test_attribute_matrix_rows_are_well_formed() -> None:
    """Every attribute row has 6 cells: ID, attribute, evidence, component, test ref, status."""
    text = _doc_text("attribute-matrix.md")
    rows = _table_rows(text, "A")
    assert rows, "attribute-matrix.md has no A-prefixed rows"
    for row in rows:
        assert len(row) == 6, f"malformed attribute row (expected 6 cells): {row}"


def test_every_attribute_has_a_test_reference() -> None:
    """Done when: every attribute has a planned test reference (CLAUDE.md T1.2)."""
    text = _doc_text("attribute-matrix.md")
    rows = _table_rows(text, "A")
    for row in rows:
        attribute_id, _attribute, _evidence, _component, test_reference, _status = row
        assert test_reference, f"{attribute_id} has no test reference"
        assert "test" in test_reference.lower(), (
            f"{attribute_id}'s test reference does not look like a test path: {test_reference!r}"
        )


def test_risk_control_matrix_rows_are_well_formed() -> None:
    """Every risk row has 4 cells: ID, risk, mitigating feature, mapped attribute(s)."""
    text = _doc_text("risk-control-matrix.md")
    rows = _table_rows(text, "R")
    assert rows, "risk-control-matrix.md has no R-prefixed rows"
    for row in rows:
        assert len(row) == 4, f"malformed risk row (expected 4 cells): {row}"


def test_every_risk_maps_to_at_least_one_defined_attribute() -> None:
    """Done when: every RCM risk maps to at least one attribute (CLAUDE.md T1.2).

    Also guards against a dangling reference: a risk that cites an
    attribute ID not defined in attribute-matrix.md would silently break
    the traceability this matrix exists to provide.
    """
    attribute_text = _doc_text("attribute-matrix.md")
    defined_attribute_ids = {row[0] for row in _table_rows(attribute_text, "A")}
    assert defined_attribute_ids, "no attributes defined in attribute-matrix.md"

    risk_text = _doc_text("risk-control-matrix.md")
    risk_rows = _table_rows(risk_text, "R")
    for row in risk_rows:
        risk_id, _risk, _mitigation, mapped_attributes = row
        mapped_ids = {
            attr_id.strip() for attr_id in mapped_attributes.split(",") if attr_id.strip()
        }
        assert mapped_ids, f"{risk_id} does not map to any attribute"
        unknown = mapped_ids - defined_attribute_ids
        assert not unknown, f"{risk_id} maps to undefined attribute id(s): {unknown}"
