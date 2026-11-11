-- Review coverage -- docs/audit/control-narrative.md ("Review Window,
-- Remediation SLA and Escalation"), attributes A06, A08.
-- One row per review-population item: 'decided' if a decision exists for
-- it, otherwise 'non_response'. A decision is timely if its calendar date is
-- on or before review_window_end.
SELECT
    rp.system                         AS system,
    rp.account_id                     AS account_id,
    CASE WHEN d.account_id IS NULL THEN 'non_response' ELSE 'decided' END AS status,
    d.decided_by                      AS decided_by,
    d.decision                        AS decision,
    CASE
        WHEN d.account_id IS NULL THEN NULL
        ELSE CAST(d.decision_ts AS DATE) <= p.review_window_end
    END                               AS timely
FROM review_population AS rp
CROSS JOIN params AS p
LEFT JOIN decisions AS d
    ON d.system = rp.system
   AND d.account_id = rp.account_id
