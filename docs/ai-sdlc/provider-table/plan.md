# Plan: one table of cloud providers (#4039)

Finding 4 of the implicit state machines audit (2026-12-31). Three places disagreed on which providers exist:
`scripts/lib/flags.sh` accepted `local|aws|azure|gcp`, `schemas/fawkes-config.v1alpha1.schema.json` accepts
`azure|aws|none`, and `infra/` has Terraform roots for `aws` and `azure` only. So `--provider gcp` passed the flag
check and then stopped at "infra/gcp not found yet".

## Approach

- `scripts/lib/providers.tsv` is the table: provider, Terraform root, the CLI `check_prereqs` requires, and how
  `require_provider_cluster` recognises its clusters. Tab-separated, so bash reads it with `awk` and tests with
  Python. It can share a format with the Terraform root table of #4036 once that is decided.
- `flags.sh` reads the provider names from the table (`provider_names`) for `--provider` validation, its error
  messages and `usage`. `gcp` has no row, so it is rejected at the flag check until `infra/gcp/main.tf` exists.
- The `case` dispatch in `cluster.sh`, `prereqs.sh` and `ignite.sh` stays as it is; the issue's done-when does not
  ask to remove it, and `providers/gcp.sh` is unreachable while `gcp` has no row. The test checks that
  `prereqs.sh` names each row's CLI.
- Accepted differences, stated in the test: `local` is flags-only (a laptop cluster, never in a config file) and
  `none` is schema-only (an existing cluster Fawkes does not provision).

Files: `scripts/lib/providers.tsv`, `scripts/lib/flags.sh`, `scripts/lib/README.md`,
`tests/unit/test_provider_table.py` and this plan.

## Verification Strategy

- `tests/unit/test_provider_table.py` was red first (8 failed: no table, flags hard-coded with `gcp`), then green
  (8 passed).
- Adding a `gcp` row without `infra/gcp` fails 5 tests; changing `prereqs.sh` so a row's CLI is not required fails
  1. Both edits were reverted.
- `tests/unit/test_ignite_modules.sh` and `tests/unit/test_validate_config.py` still pass. The existing
  `tests/bats/unit/test_flags.bats` runs in CI; it uses only `aws` and `azure`.
