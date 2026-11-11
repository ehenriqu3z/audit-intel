-- R005 Entitlement Added Since the Prior Period -- rule-specifications.md
-- Spec: for every in-scope account, flag if its P1 entitlement set contains
-- any entitlement absent from its P0 set. An account absent from P0
-- entirely has every P1 entitlement treated as new. One flag per account,
-- not per entitlement.
SELECT DISTINCT
    'R005'          AS rule_id,
    a.system        AS system,
    a.account_id    AS account_id,
    i.identity_id   AS identity_id
FROM accounts AS a
LEFT JOIN identities AS i
    ON i.identity_id = a.identity_key
JOIN entitlements_p1 AS e1
    ON e1.system = a.system
   AND e1.account_id = a.account_id
WHERE NOT EXISTS (
        SELECT 1 FROM entitlements_p0 AS e0
        WHERE e0.system = e1.system
          AND e0.account_id = e1.account_id
          AND e0.entitlement = e1.entitlement
      )
