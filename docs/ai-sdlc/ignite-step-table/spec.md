# Spec: the ignite run as one ordered step table

**Intent:** [intent.md](intent.md) | **Issue:** #4034

## Behavior

`scripts/lib/steps.sh` holds `IGNITE_STEPS`, one row per step: `name|phase|dry-run|command`.

| Field | Values |
| --- | --- |
| phase | `cluster`: left out by `--only-apps` and `--skip-cluster`. `apps`: not reached with `--only-cluster` |
| dry-run | `plan`: the step runs and handles `DRY_RUN` itself. `skip`: the step needs a real cluster |

The rows, in order: `provision_cluster`, `validate_cluster`, `bootstrap_secrets`,
`maybe_cleanup_argocd_cluster_resources`, `deploy_argocd`, `ensure_argocd_workloads`,
`wait_for_argocd_endpoints`, `seed_applications`, `store_secrets`. The first is the `cluster`
phase. `run_phase <phase>` runs that phase's rows in table order.

## Decisions

Proposed by the audit. Merging the plan PR accepts them.

| ID | Question | Answer |
| --- | --- | --- |
| D1 | What does `--resume` skip? | Only the done steps before the first step that runs. Every later step then runs too |
| D2 | Is destroy a recorded step? | No, it always runs. A destroy that succeeds, and is not a dry run, forgets every recorded run on that provider |
| D3 | D2 also forgets other clusters on that provider. Acceptable? | Yes. The cost is a run that cannot resume; the alternative skips real work |
| D4 | Dry-run output names each skipped step, `[DRY-RUN] Skipping step '<name>'`, in place of two general lines | Accept. Nothing in the repo reads the old lines |
| D5 | The code PR touches six files plus the plan row, over the limit of five in `AGENTS.md` §6 | Accept. The sixth is `tests/unit/test_openbao_secrets.py`, which reads the step order as text |

## Acceptance criteria

| ID | Passes when (tests: `tests/bats/unit/test_ignite_steps.bats`) |
| --- | --- |
| AC1 | `IGNITE_STEPS` has the nine rows above in that order, and `scripts/ignite.sh` has no `run_step` call (review of the diff) |
| AC2 | `run_phase` runs only the named phase's steps, in table order |
| AC3 | With `DRY_RUN=1`, a `skip` row prints `[DRY-RUN] Skipping step '<name>'` and does not run; a `plan` row runs |
| AC4 | With `RESUME=1`, done steps before the first step that runs are skipped, and done steps after it run |
| AC5 | Every row has a valid phase, a valid dry-run rule, a command that exists and a unique name |
| AC6 | `ignite.sh --resume ... destroy` runs `terraform destroy` even when `destroy_cluster` is recorded as done |
| AC7 | A successful destroy forgets that provider's runs and keeps the others; a dry run forgets nothing |
| AC8 | Every bats test that passed before the change still passes |
