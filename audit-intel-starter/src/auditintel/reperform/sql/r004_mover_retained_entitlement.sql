-- R004 Mover Retaining an Old-Department Entitlement -- rule-specifications.md
-- Spec: for every in-scope account whose matched identity has a
-- prior_department different from its current department, flag if any of
-- the account's current entitlements is listed under the PRIOR department in
-- the department-entitlement map but NOT under the CURRENT department.
-- An identity with no prior_department recorded is never evaluated.
-- The spec keys the map by department and entitlement only; it does not
-- say to match on system, so this query does not.
SELECT DISTINCT
    'R004'          AS rule_id,
    a.system        AS system,
    a.account_id    AS account_id,
    i.identity_id   AS identity_id
FROM accounts AS a
JOIN identities AS i
    ON i.identity_id = a.identity_key
JOIN entitlements_p1 AS e
    ON e.system = a.system
   AND e.account_id = a.account_id
WHERE coalesce(i.prior_department, '') <> ''
  AND i.prior_department <> i.department
  AND EXISTS (
        SELECT 1 FROM department_entitlement_map AS m
        WHERE m.department = i.prior_department
          AND m.entitlement = e.entitlement
      )
  AND NOT EXISTS (
        SELECT 1 FROM department_entitlement_map AS m
        WHERE m.department = i.department
          AND m.entitlement = e.entitlement
      )
