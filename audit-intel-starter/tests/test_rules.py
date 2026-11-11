"""Tests for the uar_core rule pack v1.0.0 (PLAN.md T1.8).

Covers each rule's positive, negative and boundary cases from first
principles (hand-built RuleContext fixtures, not the real synthetic
generator), plus the end-to-end check against the real answer key.
"""

from __future__ import annotations

from datetime import date

from auditintel.engine import MatchRecord
from auditintel.model import Account, Entitlement, Identity
from auditintel.rules import (
    RuleContext,
    build_rule_context,
    r001_terminated_but_active,
    r002_orphan_account,
    r003_privileged_and_dormant,
    r004_mover_retained_entitlement,
    r005_entitlement_added_since_prior,
)

AS_OF_DATE = date(2026, 3, 31)
DORMANT_DAYS = 90


def _identity(
    identity_id: str, status: str = "active", department: str = "IT", prior_department=None
):
    return Identity(
        identity_id=identity_id, status=status, hire_date=date(2015, 1, 1),
        department=department, prior_department=prior_department, worker_type="employee",
    )


def _account(
    system: str, account_id: str, identity_key: str, status: str = "active", last_login=None
):
    return Account(
        system=system, account_id=account_id, identity_key=identity_key, status=status,
        account_type="standard", last_login=last_login, created_date=date(2015, 1, 1),
    )


def _context(
    *,
    identities: list[Identity],
    accounts: list[Account],
    match_records: list[MatchRecord],
    entitlements_p1: list[Entitlement] | None = None,
    entitlements_p0: list[Entitlement] | None = None,
    privileged: set[tuple[str, str]] | None = None,
    service_register: set[tuple[str, str]] | None = None,
    department_map: dict[str, set[str]] | None = None,
    dormant_days: int = DORMANT_DAYS,
    entitlement_systems: frozenset[str] = frozenset({"erp"}),
) -> RuleContext:
    return build_rule_context(
        as_of_date=AS_OF_DATE,
        dormant_days=dormant_days,
        identities=identities,
        accounts=accounts,
        match_records=match_records,
        entitlements_p1=entitlements_p1 or [],
        entitlements_p0=entitlements_p0 or [],
        privileged_catalog=frozenset(privileged or set()),
        service_register=frozenset(service_register or set()),
        department_entitlement_map={k: frozenset(v) for k, v in (department_map or {}).items()},
        entitlement_systems=entitlement_systems,
    )


# --- R001: terminated but active -------------------------------------------------


def test_r001_flags_active_account_of_terminated_identity() -> None:
    context = _context(
        identities=[_identity("e1", status="terminated")],
        accounts=[_account("directory", "A1", "e1", status="active")],
        match_records=[MatchRecord("directory", "A1", "e1", "matched", "e1")],
    )
    flags = r001_terminated_but_active(context)
    assert len(flags) == 1
    assert flags[0].account_id == "A1"
    assert flags[0].inputs == {"account_status": "active", "identity_status": "terminated"}


def test_r001_does_not_flag_active_account_of_active_identity() -> None:
    context = _context(
        identities=[_identity("e1", status="active")],
        accounts=[_account("directory", "A1", "e1", status="active")],
        match_records=[MatchRecord("directory", "A1", "e1", "matched", "e1")],
    )
    assert r001_terminated_but_active(context) == []


def test_r001_does_not_flag_unmatched_accounts() -> None:
    """R001 only applies to matched accounts -- orphans are R002's job."""
    context = _context(
        identities=[],
        accounts=[_account("directory", "A1", "e1", status="active")],
        match_records=[MatchRecord("directory", "A1", "e1", "unmatched", None)],
    )
    assert r001_terminated_but_active(context) == []


def test_r001_boundary_rehire_does_not_flag() -> None:
    """A rehired identity resolves to status=active by the time it
    reaches the rule layer -- the boundary lives in identity resolution
    (synthetic/identity_timeline.py), not in this rule."""
    context = _context(
        identities=[_identity("e1", status="active")],  # already resolved as active (rehired)
        accounts=[_account("directory", "A1", "e1", status="active")],
        match_records=[MatchRecord("directory", "A1", "e1", "matched", "e1")],
    )
    assert r001_terminated_but_active(context) == []


# --- R002: orphan account not in the service register ----------------------------


def test_r002_flags_unmatched_unregistered_account() -> None:
    context = _context(
        identities=[], accounts=[_account("directory", "SVC-1", "unknown")],
        match_records=[MatchRecord("directory", "SVC-1", "unknown", "unmatched", None)],
    )
    flags = r002_orphan_account(context)
    assert len(flags) == 1
    assert flags[0].identity_id is None


def test_r002_does_not_flag_registered_service_account() -> None:
    context = _context(
        identities=[], accounts=[_account("directory", "svc-backup-01", "unknown")],
        match_records=[MatchRecord("directory", "svc-backup-01", "unknown", "unmatched", None)],
        service_register={("directory", "svc-backup-01")},
    )
    assert r002_orphan_account(context) == []


def test_r002_does_not_flag_matched_accounts() -> None:
    context = _context(
        identities=[_identity("e1")], accounts=[_account("directory", "A1", "e1")],
        match_records=[MatchRecord("directory", "A1", "e1", "matched", "e1")],
    )
    assert r002_orphan_account(context) == []


# --- R003: privileged and dormant -------------------------------------------------


def _priv_entitlement(account_id: str) -> Entitlement:
    return Entitlement(system="erp", account_id=account_id, entitlement="SYSTEM_ADMIN")


def test_r003_flags_privileged_dormant_past_threshold() -> None:
    from datetime import timedelta

    context = _context(
        identities=[_identity("e1")],
        accounts=[
            _account("erp", "E1", "e1", last_login=AS_OF_DATE - timedelta(days=DORMANT_DAYS + 1))
        ],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[_priv_entitlement("E1")],
        privileged={("erp", "SYSTEM_ADMIN")},
    )
    flags = r003_privileged_and_dormant(context)
    assert len(flags) == 1
    assert flags[0].inputs["days_since_login"] == DORMANT_DAYS + 1


def test_r003_boundary_exactly_dormant_days_does_not_flag() -> None:
    from datetime import timedelta

    context = _context(
        identities=[_identity("e1")],
        accounts=[
            _account("erp", "E1", "e1", last_login=AS_OF_DATE - timedelta(days=DORMANT_DAYS))
        ],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[_priv_entitlement("E1")],
        privileged={("erp", "SYSTEM_ADMIN")},
    )
    assert r003_privileged_and_dormant(context) == []


def test_r003_never_logged_in_flags_regardless_of_threshold() -> None:
    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("erp", "E1", "e1", last_login=None)],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[_priv_entitlement("E1")],
        privileged={("erp", "SYSTEM_ADMIN")},
    )
    flags = r003_privileged_and_dormant(context)
    assert len(flags) == 1
    assert flags[0].inputs["days_since_login"] is None


def test_r003_non_privileged_dormant_does_not_flag() -> None:
    from datetime import timedelta

    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("erp", "E1", "e1", last_login=AS_OF_DATE - timedelta(days=9999))],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[_priv_entitlement("E1")],
        privileged=set(),  # SYSTEM_ADMIN not in the catalog -> not privileged
    )
    assert r003_privileged_and_dormant(context) == []


def test_r003_is_scoped_to_erp_only() -> None:
    from datetime import timedelta

    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("directory", "D1", "e1", last_login=AS_OF_DATE - timedelta(days=9999))],
        match_records=[MatchRecord("directory", "D1", "e1", "matched", "e1")],
        entitlements_p1=[
            Entitlement(system="directory", account_id="D1", entitlement="Domain Admins")
        ],
        privileged={("directory", "Domain Admins")},
    )
    assert r003_privileged_and_dormant(context) == []


def test_r003_scope_follows_the_configured_entitlement_systems() -> None:
    """The same directory account flags once the control config declares
    an entitlement export for that system: scope is configuration, not a
    system name in rule code (PLAN.md T1.14.2)."""
    from datetime import timedelta

    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("directory", "D1", "e1", last_login=AS_OF_DATE - timedelta(days=9999))],
        match_records=[MatchRecord("directory", "D1", "e1", "matched", "e1")],
        entitlements_p1=[
            Entitlement(system="directory", account_id="D1", entitlement="Domain Admins")
        ],
        privileged={("directory", "Domain Admins")},
        entitlement_systems=frozenset({"directory"}),
    )
    assert [f.account_id for f in r003_privileged_and_dormant(context)] == ["D1"]


# --- R004: mover retaining old-department entitlement -----------------------------


def test_r004_flags_retained_old_department_entitlement() -> None:
    context = _context(
        identities=[_identity("e1", department="Finance", prior_department="IT")],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[Entitlement(system="erp", account_id="E1", entitlement="SYSTEM_ADMIN")],
        department_map={"IT": {"SYSTEM_ADMIN"}, "Finance": {"FINANCE_APPROVER"}},
    )
    flags = r004_mover_retained_entitlement(context)
    assert len(flags) == 1
    assert flags[0].inputs["retained_entitlements"] == ["SYSTEM_ADMIN"]


def test_r004_does_not_flag_entitlement_valid_in_both_departments() -> None:
    context = _context(
        identities=[_identity("e1", department="Finance", prior_department="IT")],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[Entitlement(system="erp", account_id="E1", entitlement="SHARED_TOOL")],
        department_map={"IT": {"SHARED_TOOL"}, "Finance": {"SHARED_TOOL"}},
    )
    assert r004_mover_retained_entitlement(context) == []


def test_r004_does_not_flag_identity_with_no_prior_department() -> None:
    context = _context(
        identities=[_identity("e1", department="IT", prior_department=None)],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p1=[Entitlement(system="erp", account_id="E1", entitlement="SYSTEM_ADMIN")],
        department_map={"IT": {"SYSTEM_ADMIN"}},
    )
    assert r004_mover_retained_entitlement(context) == []


# --- R005: entitlement added since the prior period -------------------------------


def test_r005_flags_newly_added_entitlement() -> None:
    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p0=[Entitlement(system="erp", account_id="E1", entitlement="AP_CLERK")],
        entitlements_p1=[
            Entitlement(system="erp", account_id="E1", entitlement="AP_CLERK"),
            Entitlement(system="erp", account_id="E1", entitlement="GL_VIEWER"),
        ],
    )
    flags = r005_entitlement_added_since_prior(context)
    assert len(flags) == 1
    assert flags[0].inputs["added_entitlements"] == ["GL_VIEWER"]


def test_r005_does_not_flag_unchanged_entitlements() -> None:
    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p0=[Entitlement(system="erp", account_id="E1", entitlement="AP_CLERK")],
        entitlements_p1=[Entitlement(system="erp", account_id="E1", entitlement="AP_CLERK")],
    )
    assert r005_entitlement_added_since_prior(context) == []


def test_r005_brand_new_account_flags_all_its_entitlements() -> None:
    context = _context(
        identities=[_identity("e1")],
        accounts=[_account("erp", "E1", "e1")],
        match_records=[MatchRecord("erp", "E1", "e1", "matched", "e1")],
        entitlements_p0=[],
        entitlements_p1=[Entitlement(system="erp", account_id="E1", entitlement="AP_CLERK")],
    )
    flags = r005_entitlement_added_since_prior(context)
    assert flags[0].inputs["added_entitlements"] == ["AP_CLERK"]
