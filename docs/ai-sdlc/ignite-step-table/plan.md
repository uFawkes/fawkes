# Plan: the ignite run as one ordered step table

**Spec:** [spec.md](spec.md) | **Issue:** #4034

| Batch | Change | Files |
| --- | --- | --- |
| 0 | This plan, KL-01 corrected | `docs/` |
| 1 | The table, the resume rule and the destroy handling, tests first (nine bats tests, all seen under real bats) | `scripts/lib/steps.sh` (new), `scripts/lib/common.sh`, `scripts/ignite.sh`, `scripts/lib/README.md`, `tests/bats/unit/test_ignite_steps.bats` (new), `tests/unit/test_openbao_secrets.py` |
| 2 | #4035: a successful cleanup forgets every recorded run, so `--resume` runs the apps steps again; a dry run or an unconfirmed cleanup forgets nothing (three bats tests, the first seen failing first) | `scripts/lib/common.sh`, `scripts/lib/README.md`, `tests/bats/unit/test_ignite_steps.bats` |

## Verification Strategy

- **Red first.** Before the change, tests 1 to 8 of `test_ignite_steps.bats` fail and test 9, a
  guard, passes. With the table added but `run_step` unchanged, test 4 fails with `ran make`
  followed by two `Skipping step` lines: the resume defect itself.
- **Green.** All nine pass, and the rest of `tests/bats/unit` fails only what it failed before
  (on macOS: AC-SKILL-01 in `test_weekly_metrics.bats`, which needs GNU `paste`).
- `tests/unit/test_ignite_modules.sh` and `tests/unit/test_deploy_argocd_kubeconfig.sh` pass.
- **Control.** Misspelling `seed_applications` in the table's command column fails the table test
  with `no command 'seed_aplications'`.
- **Not covered.** Every test mocks `terraform` and `kubectl`; the next real run is the first live check.
