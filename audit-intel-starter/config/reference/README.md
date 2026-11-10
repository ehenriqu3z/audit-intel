# config/reference

Reference data that is itself IPE: service-account register, privileged
entitlement catalog, department-to-entitlement map and application-owner
map. Each `<name>.csv` has a sidecar `<name>.meta.yaml` carrying
`version`, `approved_by` (a role, not a person), `approved_on` and
`effective_through`. Schema and governance checks:
`src/auditintel/model/reference_data.py` (PLAN.md T1.3). The sample
content here is illustrative; the fully planted, realistic synthetic
version arrives in PLAN.md T1.4.
