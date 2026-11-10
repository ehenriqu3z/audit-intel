# config/controls

Control config YAMLs (e.g. `uar_quarterly.yaml`) defining populations,
scoping filters with rationale, rule pack and version, review window and
remediation SLA. Schema: `src/auditintel/model/control_config.py:ControlConfig`
(PLAN.md T1.3). Paths inside `uar_quarterly.yaml` point at mapping files
(T1.5) and synthetic data (T1.4) that don't exist yet -- the config
validates against the schema today, but isn't runnable end to end until
those land.
