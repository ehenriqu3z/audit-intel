"""The synthetic generation plan (PLAN.md T1.4): every planted identity,
account and entitlement anomaly, as explicit data -- not inferred after
the fact. The same plan drives both the generated raw system exports and
the answer key, so the two can never silently drift apart.

Dates and thresholds here intentionally match `config/controls/uar_quarterly.yaml`
(T1.3's sample config); `tests/test_synthetic_generator.py` checks they stay
in sync.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

AS_OF_DATE = date(2026, 3, 31)
REVIEW_WINDOW_START = date(2026, 4, 1)
REVIEW_WINDOW_END = date(2026, 4, 14)
REMEDIATION_SLA_DAYS = 5
DORMANT_DAYS = 90

DEPARTMENTS = ["Finance", "IT", "Sales", "Operations", "Engineering", "Legal", "HR"]
ERP_FILLER_ROLES = ["AP_CLERK", "PO_APPROVER", "INVENTORY_CLERK", "VENDOR_MGMT_VIEWER"]

PRIVILEGED_ENTITLEMENTS = frozenset({"SYSTEM_ADMIN", "FINANCE_APPROVER", "Domain Admins"})
"""Must mirror config/reference/privileged_entitlement_catalog.csv -- used
by the decision simulator (generator.py) to route privileged accounts to
the application owner, the same way the real engine does (PLAN.md T1.9),
so the P1 decision file's reviewer assignments agree with reality rather
than only approximating it."""

FILLER_IDENTITY_COUNT = 180
"""E1000 .. E1179. Chosen so FILLER_IDENTITY_COUNT + len(special identities,
20) == 200, matching PLAN.md's 'about 200 HRIS identities'."""

TOP_MANAGER = "E1999"
RUBBER_STAMP_MANAGER = "E1000"
RUBBER_STAMP_REPORT_COUNT = 45
"""E1001..E1045 all report to E1000, who rubber-stamps all of their
decisions (PLAN.md T1.4: '>40 items with a median under 5 seconds')."""

TEAM_MANAGER_A = "E1046"
TEAM_MANAGER_B = "E1047"

SELF_REVIEW_IDENTITY = "E1048"
"""Normally managed by TEAM_MANAGER_A, but the decision file assigns this
identity as its own reviewer -- the self-review exception."""

WRONG_REVIEWER_IDENTITY = "E1049"
WRONG_REVIEWER_DECIDER = "E1050"
"""WRONG_REVIEWER_IDENTITY's account is decided by WRONG_REVIEWER_DECIDER,
who is not the assigned reviewer (its manager)."""

LATE_IDENTITIES = ["E1051", "E1052"]
NON_RESPONSE_IDENTITIES = ["E1053", "E1054", "E1055"]

ERP_FILLER_COUNT = 65
"""The first 65 filler identities (by id) also get an ERP account, so ERP
totals land near PLAN.md's 'about 80' once the 13 special ERP accounts
(R002/R003/R004/R005) are added: 65 + 13 = 78."""


def identity_num(identity_id: str) -> int:
    """The numeric suffix of an identity id, e.g. 'E1007' -> 1007."""
    return int(identity_id[1:])


@dataclass(frozen=True)
class PlannedIdentity:
    identity_id: str
    status: str
    hire_date: date
    department: str
    worker_type: str
    termination_date: date | None = None
    rehire_date: date | None = None
    prior_department: str | None = None
    manager: str | None = None
    note: str = ""


@dataclass(frozen=True)
class PlannedAccount:
    """One directory or ERP account, across up to three periods.

    `periods` maps period name ('p0', 'p1', 'p2') to whether the account
    exists in that period's extract -- missing means the account is not
    present (used to simulate an orphan-account removal or a verified
    revoke). `last_login` and `entitlements` may differ per period for the
    mover (R004) and new-entitlement (R005) scenarios.
    """

    system: str
    account_id: str
    identity_key: str
    account_type: str
    created_date: date
    rule_tag: str
    must_flag: bool
    reason: str
    periods: tuple[str, ...] = ("p0", "p1", "p2")
    last_login_by_period: dict[str, date | None] = field(default_factory=dict)
    entitlements_by_period: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _dormant_login(days_before_as_of: int) -> date:
    return AS_OF_DATE - timedelta(days=days_before_as_of)


def planned_identities() -> list[PlannedIdentity]:
    """The 20 explicitly planted identities plus the two org-structure
    managers needed to make the decision-simulator's reviewer assignment
    (manager-of-record) tell a coherent story."""
    return [
        PlannedIdentity(TOP_MANAGER, "active", date(2015, 1, 5), "Executive", "employee"),
        PlannedIdentity(
            RUBBER_STAMP_MANAGER, "active", date(2016, 3, 1), "Operations", "employee",
            manager=TOP_MANAGER,
        ),
        PlannedIdentity(
            TEAM_MANAGER_A, "active", date(2017, 6, 1), "Finance", "employee",
            manager=TOP_MANAGER,
        ),
        PlannedIdentity(
            TEAM_MANAGER_B, "active", date(2017, 9, 1), "IT", "employee",
            manager=TOP_MANAGER,
        ),
        # R001: terminated but active (6 identities: 5 flag, 1 not-flag)
        PlannedIdentity(
            "E9001", "active", date(2019, 2, 11), "Sales", "employee",
            termination_date=date(2026, 2, 15), manager=TOP_MANAGER,
            note="R001 flag: directory account not yet deprovisioned",
        ),
        PlannedIdentity(
            "E9002", "active", date(2018, 7, 23), "Sales", "employee",
            termination_date=date(2026, 1, 10), manager=TOP_MANAGER,
            note="R001 flag: directory account not yet deprovisioned, revoke unremediated",
        ),
        PlannedIdentity(
            "E9003", "active", date(2020, 4, 6), "Sales", "employee",
            termination_date=AS_OF_DATE, manager=TOP_MANAGER,
            note="R001 flag boundary: terminated exactly on as_of_date",
        ),
        PlannedIdentity(
            "E9004", "active", date(2022, 1, 10), "Operations", "employee",
            termination_date=date(2025, 11, 1), rehire_date=date(2026, 1, 2),
            manager=TOP_MANAGER,
            note="R001 must-not-flag: rehired before as_of_date",
        ),
        PlannedIdentity(
            "E9005", "active", date(2019, 9, 14), "IT", "employee",
            termination_date=date(2026, 2, 1), manager=TOP_MANAGER,
            note="R001 flag: ERP account not yet deprovisioned, revoke remediated in P2",
        ),
        PlannedIdentity(
            "E9006", "active", date(2021, 5, 19), "IT", "employee",
            termination_date=date(2026, 1, 20), manager=TOP_MANAGER,
            note="R001 flag: ERP account not yet deprovisioned",
        ),
        # R003: privileged and dormant (ERP only; 2 flag, 1 not-flag)
        PlannedIdentity(
            "E9020", "active", date(2015, 3, 2), "IT", "employee", manager=TOP_MANAGER,
            note="R003 flag: privileged, dormant_days + 1",
        ),
        PlannedIdentity(
            "E9021", "active", date(2021, 8, 16), "Finance", "employee", manager=TOP_MANAGER,
            note="R003 flag: privileged, never logged in",
        ),
        PlannedIdentity(
            "E9022", "active", date(2014, 11, 3), "IT", "employee", manager=TOP_MANAGER,
            note="R003 must-not-flag: privileged, dormant exactly dormant_days",
        ),
        # R004: mover retaining old-department entitlement (ERP only; 2 flag)
        PlannedIdentity(
            "E9030", "active", date(2019, 1, 14), "Finance", "employee",
            prior_department="IT", manager=TOP_MANAGER,
            note="R004 flag: moved IT -> Finance, kept SYSTEM_ADMIN",
        ),
        PlannedIdentity(
            "E9031", "active", date(2018, 10, 2), "IT", "employee",
            prior_department="Finance", manager=TOP_MANAGER,
            note="R004 flag: moved Finance -> IT, kept FINANCE_APPROVER",
        ),
        # R005: entitlement added since P0 (ERP only; 4 flag, 1 privileged)
        PlannedIdentity(
            "E9040", "active", date(2020, 2, 18), "Finance", "employee", manager=TOP_MANAGER,
            note="R005 flag: GL_VIEWER added since P0",
        ),
        PlannedIdentity(
            "E9041", "active", date(2019, 6, 9), "Operations", "employee", manager=TOP_MANAGER,
            note="R005 flag: VENDOR_MGMT_VIEWER added since P0",
        ),
        PlannedIdentity(
            "E9042", "active", date(2021, 1, 25), "Operations", "employee", manager=TOP_MANAGER,
            note="R005 flag: PAYROLL_VIEWER added since P0",
        ),
        PlannedIdentity(
            "E9043", "active", date(2017, 12, 4), "Finance", "employee", manager=TOP_MANAGER,
            note="R005 flag (privileged): SYSTEM_ADMIN added since P0",
        ),
        # Noise: must not flag anything, and must not break identity matching
        PlannedIdentity(
            "E9050", "active", date(2025, 9, 1), "Engineering", "contractor",
            termination_date=date(2026, 6, 30), manager=TOP_MANAGER,
            note="noise: contractor with a valid (future) end date",
        ),
        PlannedIdentity(
            "E9051", "leave_of_absence", date(2018, 2, 20), "Legal", "employee",
            manager=TOP_MANAGER,
            note="noise: on leave of absence, account still legitimately active",
        ),
        PlannedIdentity(
            "E9060", "active", date(2020, 5, 5), "HR", "employee", manager=TOP_MANAGER,
            note="noise: directory identity_key recorded in a different case",
        ),
        PlannedIdentity(
            "E9061", "active", date(2020, 8, 8), "HR", "employee", manager=TOP_MANAGER,
            note="noise: ERP identity_key recorded with stray whitespace",
        ),
        PlannedIdentity(
            "E9062", "active", date(2019, 3, 3), "HR", "employee", manager=TOP_MANAGER,
            note="noise: HRIS status recorded as an upper-case synonym in P1",
        ),
    ]


def filler_identities(seed: int = 0) -> list[PlannedIdentity]:
    """180 ordinary, non-anomalous identities, E1000..E1179.

    Identity id, manager and worker_type are fixed regardless of seed --
    the decision-simulator's exception scenarios (rubber-stamp, self-review,
    etc.) depend on exactly who reports to whom. Only the cosmetic
    department and hire_date vary by seed, via a dedicated local RNG.
    """
    rng = rng_for(seed)
    identities = []
    for i in range(FILLER_IDENTITY_COUNT):
        identity_id = f"E1{i:03d}"
        if identity_id in (RUBBER_STAMP_MANAGER, TEAM_MANAGER_A, TEAM_MANAGER_B):
            continue  # already in planned_identities()
        if 1 <= i <= RUBBER_STAMP_REPORT_COUNT:
            manager = RUBBER_STAMP_MANAGER
        else:
            manager = TEAM_MANAGER_A if i % 2 == 0 else TEAM_MANAGER_B
        department = rng.choice(DEPARTMENTS)
        hire_date = date(2015, 1, 1) + timedelta(days=rng.randrange(0, 3650))
        identities.append(
            PlannedIdentity(
                identity_id=identity_id,
                status="active",
                hire_date=hire_date,
                department=department,
                worker_type="employee",
                manager=manager,
            )
        )
    return identities


def planned_accounts() -> list[PlannedAccount]:
    """The 23 explicitly planted directory/ERP accounts (R001-R005 and
    noise). Filler accounts are built separately in generator.py, since
    they are a mechanical 1:1 (or 1:2) mapping from filler identities."""
    accounts: list[PlannedAccount] = []

    # R001: terminated but active
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9001", "E9001", "standard", date(2019, 2, 18),
            "R001", True, "terminated 2026-02-15, directory account still active",
            periods=("p0", "p1"),
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9002", "E9002", "standard", date(2018, 7, 30),
            "R001", True,
            "terminated 2026-01-10, directory account still active; revoke planted unremediated",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9003", "E9003", "standard", date(2020, 4, 13),
            "R001", True, "terminated exactly on as_of_date (boundary)",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9004", "E9004", "standard", date(2022, 1, 17),
            "R001", False, "rehired before as_of_date; must not flag",
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9005", "E9005", "standard", date(2019, 9, 21),
            "R001", True,
            "terminated 2026-02-01, ERP account still active; revoke planted remediated in P2",
            periods=("p0", "p1"),
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9006", "E9006", "standard", date(2021, 5, 26),
            "R001", True, "terminated 2026-01-20, ERP account still active",
        )
    )

    # R002: orphan accounts (no HRIS match, not in service register)
    accounts.append(
        PlannedAccount(
            "directory", "DIR-ORPHAN-01", "SVC-UNKNOWN-01", "service", date(2021, 3, 1),
            "R002", True, "not traceable to any identity or the service-account register",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-ORPHAN-02", "SVC-UNKNOWN-02", "service", date(2022, 6, 11),
            "R002", True, "not traceable to any identity or the service-account register",
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-ORPHAN-01", "SVC-UNKNOWN-03", "service", date(2020, 10, 9),
            "R002", True, "not traceable to any identity or the service-account register",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "svc-backup-01", "SVC-BACKUP", "service", date(2019, 1, 1),
            "R002", False, "registered in service_account_register.csv; must not flag",
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "svc-integration-01", "SVC-INTEGRATION", "service", date(2019, 1, 1),
            "R002", False, "registered in service_account_register.csv; must not flag",
        )
    )

    # R003: privileged and dormant (ERP only)
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9020", "E9020", "standard", date(2015, 3, 9),
            "R003", True, "privileged SYSTEM_ADMIN, dormant_days + 1",
            entitlements_by_period={p: ("SYSTEM_ADMIN",) for p in ("p0", "p1", "p2")},
            last_login_by_period={p: _dormant_login(DORMANT_DAYS + 1) for p in ("p0", "p1", "p2")},
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9021", "E9021", "standard", date(2021, 8, 23),
            "R003", True, "privileged FINANCE_APPROVER, never logged in",
            entitlements_by_period={p: ("FINANCE_APPROVER",) for p in ("p0", "p1", "p2")},
            last_login_by_period={p: None for p in ("p0", "p1", "p2")},
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9022", "E9022", "standard", date(2014, 11, 10),
            "R003", False, "privileged SYSTEM_ADMIN, dormant exactly dormant_days; must not flag",
            entitlements_by_period={p: ("SYSTEM_ADMIN",) for p in ("p0", "p1", "p2")},
            last_login_by_period={p: _dormant_login(DORMANT_DAYS) for p in ("p0", "p1", "p2")},
        )
    )

    # R004: mover retaining old-department entitlement (ERP only)
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9030", "E9030", "standard", date(2019, 1, 21),
            "R004", True, "moved IT -> Finance in P1 but kept IT's SYSTEM_ADMIN entitlement",
            entitlements_by_period={p: ("SYSTEM_ADMIN",) for p in ("p0", "p1", "p2")},
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9031", "E9031", "standard", date(2018, 10, 9),
            "R004", True,
            "moved Finance -> IT in P1 but kept Finance's FINANCE_APPROVER entitlement",
            entitlements_by_period={p: ("FINANCE_APPROVER",) for p in ("p0", "p1", "p2")},
        )
    )

    # R005: entitlement added since P0 (ERP only)
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9040", "E9040", "standard", date(2020, 2, 25),
            "R005", True, "GL_VIEWER added since P0",
            entitlements_by_period={
                "p0": ("AP_CLERK",),
                "p1": ("AP_CLERK", "GL_VIEWER"),
                "p2": ("AP_CLERK", "GL_VIEWER"),
            },
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9041", "E9041", "standard", date(2019, 6, 16),
            "R005", True, "VENDOR_MGMT_VIEWER added since P0",
            entitlements_by_period={
                "p0": ("PO_APPROVER",),
                "p1": ("PO_APPROVER", "VENDOR_MGMT_VIEWER"),
                "p2": ("PO_APPROVER", "VENDOR_MGMT_VIEWER"),
            },
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9042", "E9042", "standard", date(2021, 2, 1),
            "R005", True, "PAYROLL_VIEWER added since P0",
            entitlements_by_period={
                "p0": ("INVENTORY_CLERK",),
                "p1": ("INVENTORY_CLERK", "PAYROLL_VIEWER"),
                "p2": ("INVENTORY_CLERK", "PAYROLL_VIEWER"),
            },
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9043", "E9043", "standard", date(2017, 12, 11),
            "R005", True, "SYSTEM_ADMIN (privileged) added since P0",
            entitlements_by_period={
                "p0": ("AP_CLERK",),
                "p1": ("AP_CLERK", "SYSTEM_ADMIN"),
                "p2": ("AP_CLERK", "SYSTEM_ADMIN"),
            },
        )
    )

    # Noise: must not flag, and must not break identity matching
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9050", "E9050", "standard", date(2025, 9, 5),
            "noise", False, "contractor with a valid future end date",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9051", "E9051", "standard", date(2018, 2, 25),
            "noise", False, "identity on leave of absence; account legitimately active",
        )
    )
    accounts.append(
        PlannedAccount(
            "directory", "DIR-9060", "e9060", "standard", date(2020, 5, 9),
            "noise", False, "identity_key recorded in lower case vs. HRIS",
        )
    )
    accounts.append(
        PlannedAccount(
            "erp", "ERP-9061", " E9061", "standard", date(2020, 8, 12),
            "noise", False, "identity_key recorded with leading whitespace vs. HRIS",
        )
    )

    return accounts


def rng_for(seed: int) -> random.Random:
    """A dedicated, local RNG instance -- never the global `random` module,
    so determinism never depends on import order or other code touching
    the shared global state."""
    return random.Random(seed)
