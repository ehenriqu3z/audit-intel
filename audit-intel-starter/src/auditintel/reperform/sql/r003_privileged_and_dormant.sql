-- R003 Privileged and Dormant -- rule-specifications.md
-- Spec: for every in-scope account holding at least one entitlement listed
-- in the privileged-entitlement catalog, flag if last_login is null (never
-- logged in) or (as_of_date - last_login) in days is STRICTLY greater than
-- dormant_days. Exactly dormant_days must not flag.
-- The spec scopes this rule to the one system with an entitlements export;
-- here that scope comes from the data (only that system has entitlement
-- snapshots), so no system name is written into this query.
SELECT
    'R003'          AS rule_id,
    a.system        AS system,
    a.account_id    AS account_id,
    i.identity_id   AS identity_id
FROM accounts AS a
CROSS JOIN params AS p
LEFT JOIN identities AS i
    ON i.identity_id = a.identity_key
WHERE EXISTS (
        SELECT 1
        FROM entitlements_p1 AS e
        JOIN privileged_catalog AS c
            ON c.system = e.system
           AND c.entitlement = e.entitlement
        WHERE e.system = a.system
          AND e.account_id = a.account_id
      )
  AND (
        a.last_login IS NULL
        OR date_diff('day', a.last_login, p.as_of_date) > p.dormant_days
      )
