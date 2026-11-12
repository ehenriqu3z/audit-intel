-- Remediation -- docs/audit/control-narrative.md ("Remediation SLA"),
-- attribute A11.
-- Every decision whose configured label means the 'remove' outcome (the
-- control config's decision_labels, PLAN.md T2.3) is checked against the
-- follow-up (P2) extract:
--   absent from P2                                  -> 'remediated'
--   present, evaluation date past the SLA deadline  -> 'late'
--   present, still within the SLA                   -> 'open'
-- SLA deadline = decision date + remediation_sla_days (calendar days; see
-- PROGRESS.md T1.11 for the business-day wording in the narrative).
-- Evaluation date = review_window_end + remediation_sla_days + 1: the
-- control's documented stand-in for the P2 extract date, which control
-- config does not yet record (PLAN.md T1.10).
WITH revokes AS (
    SELECT
        d.system,
        d.account_id,
        CAST(d.decision_ts AS DATE) + p.remediation_sla_days AS sla_deadline,
        p.review_window_end + (p.remediation_sla_days + 1)   AS evaluation_date
    FROM decisions AS d
    CROSS JOIN params AS p
    WHERE d.outcome = 'remove'
)
SELECT
    r.system,
    r.account_id,
    r.sla_deadline,
    CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM follow_up_accounts AS f
            WHERE f.system = r.system AND f.account_id = r.account_id
        ) THEN 'remediated'
        WHEN r.evaluation_date > r.sla_deadline THEN 'late'
        ELSE 'open'
    END AS status
FROM revokes AS r
