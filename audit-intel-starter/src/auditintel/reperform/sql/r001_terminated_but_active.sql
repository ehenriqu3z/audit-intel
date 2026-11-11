-- R001 Terminated But Active -- docs/audit/rule-specifications.md, uar_core 1.0.0
-- Spec: for every in-scope account matched to exactly one identity, flag if
-- the account's status is 'active' and the matched identity's status is
-- 'terminated'.
-- "Matched to exactly one identity": identity_id uniqueness in `identities`
-- is asserted before any rule runs (workspace.assert_unique_identities), so
-- an equi-join here can never fan out.
SELECT
    'R001'          AS rule_id,
    a.system        AS system,
    a.account_id    AS account_id,
    i.identity_id   AS identity_id
FROM accounts AS a
JOIN identities AS i
    ON i.identity_id = a.identity_key
WHERE a.status = 'active'
  AND i.status = 'terminated'
