# config/controls

Control config YAMLs (e.g. `uar_quarterly.yaml`) defining populations,
scoping filters with rationale, rule pack and version, review window and
remediation SLA. Schema: `src/auditintel/model/control_config.py:ControlConfig`
(PLAN.md T1.3). Paths inside `uar_quarterly.yaml` point at mapping files
(T1.5) and synthetic data (T1.4) that don't exist yet -- the config
validates against the schema today, but isn't runnable end to end until
those land.

Two configs, one engine (PLAN.md T2.3):

- `uar_quarterly.yaml`: the standard UAR. Its labels and routing reproduce
  the Phase 1 behaviour exactly.
- `uar_client_variant.yaml`: a sample client variant on the same code.
  Different decision labels, business-unit reviewer routing, an
  overridden R003 threshold and a disabled R005 with rationale. Every
  difference is recorded in the run manifest's `customization` block and
  the evidence index.
