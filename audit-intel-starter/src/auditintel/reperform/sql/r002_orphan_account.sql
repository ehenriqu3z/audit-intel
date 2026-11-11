-- R002 Orphan Account Not in the Service Register -- rule-specifications.md
-- Spec: for every in-scope account whose match status is 'unmatched', flag
-- unless (system, account_id) appears in the service-account register.
-- 'unmatched' = no in-scope identity carries the account's identity key.
SELECT
    'R002'          AS rule_id,
    a.system        AS system,
    a.account_id    AS account_id,
    CAST(NULL AS VARCHAR) AS identity_id
FROM accounts AS a
WHERE NOT EXISTS (
        SELECT 1 FROM identities AS i WHERE i.identity_id = a.identity_key
      )
  AND NOT EXISTS (
        SELECT 1
        FROM service_register AS r
        WHERE r.system = a.system
          AND r.account_id = a.account_id
      )
