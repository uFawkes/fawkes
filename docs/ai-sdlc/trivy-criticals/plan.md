# Plan: no open critical Trivy findings

- AZU-0012: the storage example turned network rules off. Turn them on, so the module's
  `Deny` default applies.
- AWS-0104: accept the EKS module's all-egress node rule, scoped to that module file, as
  #1539 decided. Merging the entry is the owner's acceptance.

No deployed resource changes: nothing in `infra/` applies the example.

## Verification Strategy

The CI repo scan, limited to critical misconfigurations, lists both before and neither
after. `tests/unit/test_trivy_ignores.py` holds the ignore to one path. `terraform fmt`
and `validate` pass on the example. No apply.
