# Intent: the ignite run as one ordered step table

**Traces to:** [release roadmap](../release-roadmap/plan.md), Continuous improvement | **Issue:** #4034 |
**Source:** implicit state machines audit of 2026-12-31, finding 3

## Problem

`scripts/ignite.sh` runs nine steps in a fixed order, but that order exists only as the order of
calls in `main()`. The state file records each step as done with no order, and records a destroy
like any other step. Two defects follow, both reproduced:

- When the cluster is made again, `--resume` still skips every later step recorded as done, then
  prints the success summary for a cluster that has no Argo CD.
- `--resume ... destroy` skips the destroy if an earlier one is recorded as done.

## Outcome

A run that is resumed, or repeated after a destroy, does the steps the cluster needs and never
reports success for work it skipped. Whoever adds or reorders a step edits one table.
Not in scope: what a step does, the flags, provider dispatch, and the audit's other findings.

## Where the audit's other findings went

Each was checked against `main` at `6bba7a075` before it was filed.

| Finding | Went to | Changed from the audit |
| --- | --- | --- |
| 1 Terraform root lifecycle | #4036, and KL-01 corrected | #2126 is closed, not open. `infra/azure` is still applied by hand on purpose, which AC-BETA-03 has to settle (#2353) |
| 2 Promotion lifecycle | #4037 (wrong environment on the marker), #4038 (promotion state) | Split in two: the first is a small fix. The nightly deployment-event check accepts any environment name |
| 3 Ignite run | This feature, and #4035 | `cleanup` followed by `--resume` has the same fault; the audit does not list it. #4035 edits the same files, so it starts after this merges |
| 4 Provider list | #4039 | None |
| 5 Roles | #4040 | Narrowed to a read-only test, so no RBAC changes |
| 6 Suite board | No action | The rules live in uFawkes.dev |
| 7 Service status fields | Comment on #2301 | Done as each service moves into a monolith |
