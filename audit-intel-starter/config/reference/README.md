# config/reference

Reference data that is itself IPE: service-account register, privileged
entitlement catalog, department-to-entitlement map and application-owner
map. Each `<name>.csv` has a sidecar `<name>.meta.yaml` carrying
`version`, `approved_by` (a role, not a person), `approved_on` and
`effective_through`. Schema and governance checks:
`src/auditintel/model/reference_data.py` (PLAN.md T1.3). The sample
content here is illustrative; the fully planted, realistic synthetic
version arrives in PLAN.md T1.4.

`business_unit_owner_map.csv` (PLAN.md T2.3) is read only by a control
whose `reviewer_routing` has a `field_owner` step naming it (the sample
client variant, `config/controls/uar_client_variant.yaml`). Columns:
`value` (the identity attribute value, here a department) and
`owner_email`. A value missing from the map fails the run closed.
