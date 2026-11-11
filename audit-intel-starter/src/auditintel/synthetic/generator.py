"""Orchestrates the synthetic generator (PLAN.md T1.4): builds the raw
HRIS/Directory/ERP exports for P0/P1/P2, control totals, the answer key
(`expected_flags.json`, `expected_review_exceptions.json`), and the P1
reviewer decision file, all from `synthetic.plan`'s single source of
truth, and writes them deterministically under `data/synthetic/`.

The planted anomalies (who, which rule, must-flag or not) never change
with the seed -- only cosmetic filler detail (department, hire date, an
ERP filler role pick) does. That is what lets the answer key stay valid
for any seed while `--seed` still means something.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from auditintel.io_utils import write_csv, write_json
from auditintel.synthetic import plan
from auditintel.synthetic.identity_timeline import department_as_of, resolve_identity_as_of

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data" / "synthetic"

P0_DATE = date(2025, 12, 31)
P1_DATE = plan.AS_OF_DATE
P2_DATE = date(2026, 4, 20)
PERIOD_DATES = {"p0": P0_DATE, "p1": P1_DATE, "p2": P2_DATE}
PERIODS = ("p0", "p1", "p2")

FILLER_LAST_LOGIN = plan.AS_OF_DATE - timedelta(days=10)

RAW_STATUS = {"active": "Active", "terminated": "Terminated", "leave_of_absence": "LOA"}
RAW_WORKER_TYPE = {"employee": "Employee", "contractor": "Contractor"}
DIRECTORY_ACCOUNT_TYPE_RAW = {"standard": "User", "service": "Service"}
ERP_ACCOUNT_KIND_RAW = {"standard": "Std", "service": "Svc"}

APP_OWNER_EMAIL = {
    "directory": "app-owner-directory@example.com",
    "erp": "app-owner-erp@example.com",
}

REVOKE_ACCOUNT_IDS = {"DIR-9001", "ERP-9005", "DIR-9002"}
"""DIR-9001 and ERP-9005 are removed by P2 (remediated); DIR-9002 is not
(unremediated) -- see plan.py's `periods` override on those two accounts."""

HRIS_FIELDS = [
    "emp_id", "emp_status", "hire_dt", "term_dt", "rehire_dt",
    "dept", "prior_dept", "mgr_emp_id", "worker_type",
]
DIRECTORY_FIELDS = ["guid", "status", "acct_type", "upn_key", "last_signin", "created_on"]
ERP_ACCOUNT_FIELDS = [
    "erp_user_id", "acct_status", "acct_kind", "emp_ref", "last_login_dt", "created_dt",
]
ERP_ROLE_FIELDS = ["erp_user_id", "role_code"]
DECISION_FIELDS = [
    "system", "account_id", "assigned_reviewer_id", "deciding_reviewer_id",
    "reviewer_email", "decision", "decision_timestamp", "comment", "review_population_sha256",
]


def _stable_int(key: str, modulo: int) -> int:
    """A deterministic pseudo-random integer in [0, modulo), independent of
    Python's randomized string hashing (never use the builtin hash())."""
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return int(digest, 16) % modulo


def all_identities(seed: int) -> list[plan.PlannedIdentity]:
    return plan.planned_identities() + plan.filler_identities(seed)


def identities_by_id(seed: int) -> dict[str, plan.PlannedIdentity]:
    return {identity.identity_id: identity for identity in all_identities(seed)}


def filler_directory_accounts(seed: int) -> list[plan.PlannedAccount]:
    accounts = []
    for identity in plan.filler_identities(seed):
        num = plan.identity_num(identity.identity_id)
        accounts.append(
            plan.PlannedAccount(
                system="directory",
                account_id=f"DIR-{num}",
                identity_key=identity.identity_id,
                account_type="standard",
                created_date=identity.hire_date,
                rule_tag="filler",
                must_flag=False,
                reason="ordinary filler account",
            )
        )
    return accounts


def filler_erp_accounts(seed: int) -> list[plan.PlannedAccount]:
    rng = plan.rng_for(seed)
    fillers = sorted(
        plan.filler_identities(seed), key=lambda identity: plan.identity_num(identity.identity_id)
    )
    chosen = fillers[: plan.ERP_FILLER_COUNT]
    accounts = []
    for identity in chosen:
        num = plan.identity_num(identity.identity_id)
        role = rng.choice(plan.ERP_FILLER_ROLES)
        accounts.append(
            plan.PlannedAccount(
                system="erp",
                account_id=f"ERP-{num}",
                identity_key=identity.identity_id,
                account_type="standard",
                created_date=identity.hire_date,
                rule_tag="filler",
                must_flag=False,
                reason="ordinary filler account",
                entitlements_by_period={period: (role,) for period in PERIODS},
            )
        )
    return accounts


SECONDARY_DIRECTORY_ACCOUNT_COUNT = 30
"""The first 30 filler identities (by id) also get a second, admin-use
directory account -- realistic (many users hold a standard + an admin
account) and brings directory totals near PLAN.md's 'about 220'."""


def filler_secondary_directory_accounts(seed: int) -> list[plan.PlannedAccount]:
    """Drawn from identity numbers > 1055 -- past the rubber-stamp range
    (1001-1045) and every other named decision-simulator special case
    (1046-1055), so this padding never silently changes those counts."""
    fillers = sorted(
        (
            identity
            for identity in plan.filler_identities(seed)
            if plan.identity_num(identity.identity_id) > 1055
        ),
        key=lambda identity: plan.identity_num(identity.identity_id),
    )
    chosen = fillers[:SECONDARY_DIRECTORY_ACCOUNT_COUNT]
    return [
        plan.PlannedAccount(
            system="directory",
            account_id=f"DIR-{plan.identity_num(identity.identity_id)}-ADM",
            identity_key=identity.identity_id,
            account_type="standard",
            created_date=identity.hire_date,
            rule_tag="filler",
            must_flag=False,
            reason="ordinary filler admin-use secondary account",
        )
        for identity in chosen
    ]


def all_directory_accounts(seed: int) -> list[plan.PlannedAccount]:
    planted = [account for account in plan.planned_accounts() if account.system == "directory"]
    return planted + filler_directory_accounts(seed) + filler_secondary_directory_accounts(seed)


def all_erp_accounts(seed: int) -> list[plan.PlannedAccount]:
    planted = [account for account in plan.planned_accounts() if account.system == "erp"]
    return planted + filler_erp_accounts(seed)


def build_hris(seed: int) -> dict[str, list[dict]]:
    identities = all_identities(seed)
    periods: dict[str, list[dict]] = {}
    for period, as_of in PERIOD_DATES.items():
        rows = []
        for identity in identities:
            status, term, rehire = resolve_identity_as_of(identity, as_of)
            raw_status = RAW_STATUS[status]
            if identity.identity_id == "E9062" and period == "p1":
                raw_status = raw_status.upper()  # planted status-synonym noise
            rows.append(
                {
                    "emp_id": identity.identity_id,
                    "emp_status": raw_status,
                    "hire_dt": identity.hire_date.isoformat(),
                    "term_dt": term.isoformat() if term else "",
                    "rehire_dt": rehire.isoformat() if rehire else "",
                    "dept": department_as_of(identity, period),
                    "prior_dept": identity.prior_department or "",
                    "mgr_emp_id": identity.manager or "",
                    "worker_type": RAW_WORKER_TYPE[identity.worker_type],
                }
            )
        periods[period] = rows
    return periods


def build_directory(seed: int) -> dict[str, list[dict]]:
    accounts = all_directory_accounts(seed)
    periods: dict[str, list[dict]] = {}
    for period in PERIODS:
        rows = []
        for account in accounts:
            if period not in account.periods:
                continue
            last_login = account.last_login_by_period.get(period, FILLER_LAST_LOGIN)
            rows.append(
                {
                    "guid": account.account_id,
                    "status": "Enabled",
                    "acct_type": DIRECTORY_ACCOUNT_TYPE_RAW[account.account_type],
                    "upn_key": account.identity_key,
                    "last_signin": last_login.isoformat() if last_login else "",
                    "created_on": account.created_date.isoformat(),
                }
            )
        periods[period] = rows
    return periods


def build_erp_accounts(seed: int) -> dict[str, list[dict]]:
    accounts = all_erp_accounts(seed)
    periods: dict[str, list[dict]] = {}
    for period in PERIODS:
        rows = []
        for account in accounts:
            if period not in account.periods:
                continue
            last_login = account.last_login_by_period.get(period, FILLER_LAST_LOGIN)
            rows.append(
                {
                    "erp_user_id": account.account_id,
                    "acct_status": "A",
                    "acct_kind": ERP_ACCOUNT_KIND_RAW[account.account_type],
                    "emp_ref": account.identity_key,
                    "last_login_dt": last_login.isoformat() if last_login else "",
                    "created_dt": account.created_date.isoformat(),
                }
            )
        periods[period] = rows
    return periods


def _entitlements_for_period(account: plan.PlannedAccount, period: str) -> tuple[str, ...]:
    """The account's entitlements for one period, falling back to its
    stable, deterministic filler role if none were explicitly planted."""
    roles = account.entitlements_by_period.get(period)
    if roles is None:
        pool_size = len(plan.ERP_FILLER_ROLES)
        roles = (plan.ERP_FILLER_ROLES[_stable_int(account.account_id, pool_size)],)
    return roles


def _is_privileged_account(account: plan.PlannedAccount, period: str = "p1") -> bool:
    return any(
        entitlement in plan.PRIVILEGED_ENTITLEMENTS
        for entitlement in _entitlements_for_period(account, period)
    )


def build_erp_roles(seed: int) -> dict[str, list[dict]]:
    accounts = all_erp_accounts(seed)
    periods: dict[str, list[dict]] = {}
    for period in PERIODS:
        rows = []
        for account in accounts:
            if period not in account.periods:
                continue
            for role in _entitlements_for_period(account, period):
                rows.append({"erp_user_id": account.account_id, "role_code": role})
        periods[period] = rows
    return periods


def build_control_totals(
    hris: dict[str, list[dict]],
    directory: dict[str, list[dict]],
    erp_accounts: dict[str, list[dict]],
) -> dict[str, dict[str, int]]:
    """Independent control totals: for this clean, non-faulted generation,
    they exactly equal the extract row counts -- the mismatch fault is a
    separate, deliberately injected fixture, not part of this output."""
    return {
        "hris": {period: len(rows) for period, rows in hris.items()},
        "directory": {period: len(rows) for period, rows in directory.items()},
        "erp": {period: len(rows) for period, rows in erp_accounts.items()},
    }


def build_expected_flags() -> list[dict]:
    flags = [
        {
            "rule_id": account.rule_tag,
            "system": account.system,
            "account_id": account.account_id,
            "identity_key": account.identity_key,
            "reason": account.reason,
        }
        for account in plan.planned_accounts()
        if account.must_flag and account.rule_tag.startswith("R")
    ]
    return sorted(flags, key=lambda flag: (flag["rule_id"], flag["system"], flag["account_id"]))


def assigned_reviewer_for(
    account: plan.PlannedAccount, by_id_normalized: dict[str, plan.PlannedIdentity]
) -> str:
    """Mirrors the real reviewer-assignment rule (PLAN.md T1.9): the
    application owner for service accounts and privileged ERP
    entitlements, otherwise the account holder's manager. Looks up
    `identity_key` normalized the same way the real connector mapping
    normalizes it (PLAN.md T1.5), so planted ID-noise accounts (case,
    whitespace) resolve to the same assignment a real run would compute.
    """
    if account.account_type == "service":
        return APP_OWNER_EMAIL[account.system]
    if account.system == "erp" and _is_privileged_account(account):
        return APP_OWNER_EMAIL[account.system]
    identity = by_id_normalized.get(account.identity_key.strip().lower())
    if identity is None or identity.manager is None:
        return APP_OWNER_EMAIL[account.system]
    return identity.manager


def reviewer_email_for(reviewer_id: str) -> str:
    if "@" in reviewer_id:
        return reviewer_id
    return f"{reviewer_id.lower()}@example.com"


def _window_timestamp(key: str) -> str:
    window_days = (plan.REVIEW_WINDOW_END - plan.REVIEW_WINDOW_START).days
    decision_date = plan.REVIEW_WINDOW_START + timedelta(days=_stable_int(key, window_days + 1))
    hour = 8 + _stable_int(f"{key}-hour", 9)
    minute = _stable_int(f"{key}-minute", 60)
    return f"{decision_date.isoformat()}T{hour:02d}:{minute:02d}:00"


def _late_timestamp(days_late: int) -> str:
    decision_date = plan.REVIEW_WINDOW_END + timedelta(days=days_late)
    return f"{decision_date.isoformat()}T10:00:00"


def _p1_accounts(seed: int) -> list[plan.PlannedAccount]:
    directory_accounts = all_directory_accounts(seed)
    erp_accounts = all_erp_accounts(seed)
    return [a for a in directory_accounts if "p1" in a.periods] + [
        a for a in erp_accounts if "p1" in a.periods
    ]


def rubber_stamp_accounts_for(seed: int) -> list[plan.PlannedAccount]:
    """Every account (directory and ERP both) held by one of the 45
    identities who report to `RUBBER_STAMP_MANAGER` -- deliberately not
    scoped to one system, since the rubber-stamp *behavior* this plants
    is "this manager approves everything assigned to them in seconds,"
    which is just as real across both of an identity's accounts as one.
    """
    rubber_stamp_identities = {f"E1{i:03d}" for i in range(1, plan.RUBBER_STAMP_REPORT_COUNT + 1)}
    return sorted(
        (a for a in _p1_accounts(seed) if a.identity_key in rubber_stamp_identities),
        key=lambda a: a.account_id,
    )


def build_decisions(seed: int) -> list[dict]:
    by_id_normalized = {
        identity_id.lower(): identity for identity_id, identity in identities_by_id(seed).items()
    }
    p1_accounts = _p1_accounts(seed)
    rubber_stamp_accounts = rubber_stamp_accounts_for(seed)
    rubber_stamp_ids = {a.account_id for a in rubber_stamp_accounts}
    non_response_ids = {f"DIR-{plan.identity_num(i)}" for i in plan.NON_RESPONSE_IDENTITIES}

    rows = []
    base_time = datetime(2026, 4, 2, 9, 0, 0)
    for index, account in enumerate(rubber_stamp_accounts):
        timestamp = base_time + timedelta(seconds=3 * index)
        rows.append(
            {
                "system": account.system,
                "account_id": account.account_id,
                "assigned_reviewer_id": plan.RUBBER_STAMP_MANAGER,
                "deciding_reviewer_id": plan.RUBBER_STAMP_MANAGER,
                "reviewer_email": reviewer_email_for(plan.RUBBER_STAMP_MANAGER),
                "decision": "retain",
                "decision_timestamp": timestamp.isoformat(),
                "comment": "",
            }
        )

    for account in p1_accounts:
        if account.account_id in rubber_stamp_ids or account.account_id in non_response_ids:
            continue

        assigned = assigned_reviewer_for(account, by_id_normalized)
        deciding = assigned
        decision = "retain"
        timestamp = _window_timestamp(account.account_id)
        comment = ""

        if account.account_id in REVOKE_ACCOUNT_IDS:
            decision = "revoke"
            comment = "terminated identity; access no longer appropriate"

        # Each of these exceptions is planted on exactly one account (its
        # directory account) -- several of these identities also hold an
        # ERP account (PLAN.md T1.10 found this the hard way: without the
        # `system == "directory"` guard, an identity with both an account
        # here and in ERP would double every one of these exceptions).
        if account.system == "directory" and account.identity_key == plan.SELF_REVIEW_IDENTITY:
            assigned = account.identity_key
            deciding = account.identity_key
        if account.system == "directory" and account.identity_key == plan.WRONG_REVIEWER_IDENTITY:
            deciding = plan.WRONG_REVIEWER_DECIDER
        if account.system == "directory" and account.identity_key in plan.LATE_IDENTITIES:
            days_late = 2 if account.identity_key == plan.LATE_IDENTITIES[0] else 3
            timestamp = _late_timestamp(days_late)

        rows.append(
            {
                "system": account.system,
                "account_id": account.account_id,
                "assigned_reviewer_id": assigned,
                "deciding_reviewer_id": deciding,
                "reviewer_email": reviewer_email_for(deciding),
                "decision": decision,
                "decision_timestamp": timestamp,
                "comment": comment,
            }
        )
    return rows


def build_expected_review_exceptions(seed: int) -> list[dict]:
    by_id = identities_by_id(seed)
    exceptions = [
        {
            "exception_type": "self_review",
            "system": "directory",
            "account_id": f"DIR-{plan.identity_num(plan.SELF_REVIEW_IDENTITY)}",
            "reviewer_id": plan.SELF_REVIEW_IDENTITY,
        }
    ]
    for index, identity_id in enumerate(plan.LATE_IDENTITIES, start=2):
        exceptions.append(
            {
                "exception_type": "late",
                "system": "directory",
                "account_id": f"DIR-{plan.identity_num(identity_id)}",
                "days_late": index,
            }
        )
    for identity_id in plan.NON_RESPONSE_IDENTITIES:
        exceptions.append(
            {
                "exception_type": "non_response",
                "system": "directory",
                "account_id": f"DIR-{plan.identity_num(identity_id)}",
            }
        )
    exceptions.append(
        {
            "exception_type": "rubber_stamp",
            "reviewer_id": plan.RUBBER_STAMP_MANAGER,
            "item_count": len(rubber_stamp_accounts_for(seed)),
            "seconds_between_decisions": 3,
        }
    )
    exceptions.append(
        {
            "exception_type": "unremediated_revoke",
            "system": "directory",
            "account_id": "DIR-9002",
            "identity_key": "E9002",
        }
    )
    exceptions.append(
        {
            "exception_type": "wrong_reviewer",
            "system": "directory",
            "account_id": f"DIR-{plan.identity_num(plan.WRONG_REVIEWER_IDENTITY)}",
            "assigned_reviewer_id": by_id[plan.WRONG_REVIEWER_IDENTITY].manager,
            "deciding_reviewer_id": plan.WRONG_REVIEWER_DECIDER,
        }
    )
    return exceptions


@dataclass(frozen=True)
class GenerationSummary:
    seed: int
    output_dir: Path
    hris_counts: dict[str, int]
    directory_counts: dict[str, int]
    erp_counts: dict[str, int]
    flag_count: int
    exception_count: int
    decision_count: int


def generate(seed: int, output_dir: Path | None = None) -> GenerationSummary:
    """Build and write the full P0/P1/P2 synthetic population, control
    totals and answer key for one seed. Deterministic: re-running with the
    same seed and output_dir overwrites with byte-identical content."""
    output_dir = output_dir or DEFAULT_OUTPUT_DIR

    hris = build_hris(seed)
    directory = build_directory(seed)
    erp_accounts = build_erp_accounts(seed)
    erp_roles = build_erp_roles(seed)
    control_totals = build_control_totals(hris, directory, erp_accounts)
    expected_flags = build_expected_flags()

    for period, rows in hris.items():
        write_csv(output_dir / "hris" / f"{period}.csv", HRIS_FIELDS, rows)
    for period, rows in directory.items():
        write_csv(output_dir / "directory" / f"{period}.csv", DIRECTORY_FIELDS, rows)
    for period, rows in erp_accounts.items():
        write_csv(output_dir / "erp" / f"{period}_accounts.csv", ERP_ACCOUNT_FIELDS, rows)
    for period, rows in erp_roles.items():
        write_csv(output_dir / "erp" / f"{period}_roles.csv", ERP_ROLE_FIELDS, rows)

    write_json(output_dir / "hris" / "control_totals.json", control_totals["hris"])
    write_json(output_dir / "directory" / "control_totals.json", control_totals["directory"])
    write_json(output_dir / "erp" / "control_totals.json", control_totals["erp"])
    write_json(output_dir / "expected_flags.json", expected_flags)

    return GenerationSummary(
        seed=seed,
        output_dir=output_dir,
        hris_counts=control_totals["hris"],
        directory_counts=control_totals["directory"],
        erp_counts=control_totals["erp"],
        flag_count=len(expected_flags),
        exception_count=0,
        decision_count=0,
    )


def generate_decisions(
    seed: int, output_dir: Path | None = None, review_population_sha256: str | None = None
) -> GenerationSummary:
    """Build and write the P1 reviewer decision file and the expected
    review-exceptions answer key for one seed. Independent of `generate()`
    having run first: the account/identity population it needs is
    recomputed deterministically from the same seed.

    `review_population_sha256` simulates reviewers answering the packets
    of one prepared run: every decision row cites the hash of the review
    population those packets came from (PLAN.md T1.14.1). Left blank, the
    file is rejected by `auditintel review ingest`, as an unbound decision
    file should be."""
    output_dir = output_dir or DEFAULT_OUTPUT_DIR

    decisions = [
        {**row, "review_population_sha256": review_population_sha256 or ""}
        for row in build_decisions(seed)
    ]
    expected_exceptions = build_expected_review_exceptions(seed)

    write_csv(output_dir / "decisions_p1.csv", DECISION_FIELDS, decisions)
    write_json(output_dir / "expected_review_exceptions.json", expected_exceptions)

    hris = build_hris(seed)
    directory = build_directory(seed)
    erp_accounts = build_erp_accounts(seed)
    control_totals = build_control_totals(hris, directory, erp_accounts)

    return GenerationSummary(
        seed=seed,
        output_dir=output_dir,
        hris_counts=control_totals["hris"],
        directory_counts=control_totals["directory"],
        erp_counts=control_totals["erp"],
        flag_count=0,
        exception_count=len(expected_exceptions),
        decision_count=len(decisions),
    )
