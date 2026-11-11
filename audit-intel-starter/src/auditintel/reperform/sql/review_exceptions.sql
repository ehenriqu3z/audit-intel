-- Review exceptions -- docs/audit/control-narrative.md, attributes A06-A11.
-- Output: exception_type, subject (system/account_id, or the reviewer for a
-- pattern exception), detail (days late / item count, else empty).
--
--   non_response        : population item with no decision.
--   late                : decision date after review_window_end.
--   self_review         : the decider is the account holder.
--   wrong_reviewer      : not self-review, and decider <> assigned reviewer.
--   rubber_stamp        : a decider with >= rubber_stamp_min_items decisions
--                         whose median gap between consecutive decisions is
--                         < rubber_stamp_max_median_seconds.
--   unremediated_revoke : a revoke whose remediation status is not
--                         'remediated' (reads the `remediation` table, built
--                         from remediation.sql).
WITH joined AS (
    SELECT rp.system, rp.account_id, rp.identity_id, rp.assigned_reviewer,
           d.decided_by, d.decision_ts
    FROM review_population AS rp
    JOIN decisions AS d
        ON d.system = rp.system AND d.account_id = rp.account_id
),
gaps AS (
    SELECT decided_by,
           epoch(decision_ts - lag(decision_ts) OVER (
               PARTITION BY decided_by ORDER BY decision_ts
           )) AS gap_seconds
    FROM decisions
),
per_reviewer AS (
    SELECT decided_by, count(*) AS item_count, median(gap_seconds) AS median_gap
    FROM gaps
    GROUP BY decided_by
)
SELECT 'non_response' AS exception_type,
       rp.system || '/' || rp.account_id AS subject,
       '' AS detail
FROM review_population AS rp
WHERE NOT EXISTS (
    SELECT 1 FROM decisions AS d
    WHERE d.system = rp.system AND d.account_id = rp.account_id
)

UNION ALL
SELECT 'late', j.system || '/' || j.account_id,
       CAST(date_diff('day', p.review_window_end, CAST(j.decision_ts AS DATE)) AS VARCHAR)
FROM joined AS j CROSS JOIN params AS p
WHERE CAST(j.decision_ts AS DATE) > p.review_window_end

UNION ALL
SELECT 'self_review', j.system || '/' || j.account_id, ''
FROM joined AS j
WHERE coalesce(j.identity_id, '') <> '' AND j.decided_by = j.identity_id

UNION ALL
SELECT 'wrong_reviewer', j.system || '/' || j.account_id, ''
FROM joined AS j
WHERE NOT (coalesce(j.identity_id, '') <> '' AND j.decided_by = j.identity_id)
  AND j.decided_by <> j.assigned_reviewer

UNION ALL
SELECT 'rubber_stamp', r.decided_by, CAST(r.item_count AS VARCHAR)
FROM per_reviewer AS r CROSS JOIN params AS p
WHERE r.item_count >= p.rubber_stamp_min_items
  AND r.median_gap IS NOT NULL
  AND r.median_gap < p.rubber_stamp_max_median_seconds

UNION ALL
SELECT 'unremediated_revoke', m.system || '/' || m.account_id, ''
FROM remediation AS m
WHERE m.status <> 'remediated'
