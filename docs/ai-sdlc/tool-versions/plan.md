# Plan: one tools.versions file, checked by the doctor and against CI

**Traces to:** fawkes#2979

## Problem

A session's first commit was blocked because terraform, tflint and terraform-docs were not
installed, and pre-push failed twice because mkdocs was not on PATH. Once installed, the tools
were newer than CI. `.hook-tools` pinned five PATH tools, three of them at versions CI no longer
uses (helm, kustomize, yq), and `make doctor` never read it.

## Changes

1. `tools.versions` at the repo root pins every PATH tool a hook runs (`<tool> <version>
   <version command>`), at the versions CI installs today.
2. `scripts/hooks-doctor.sh` reads `tools.versions` instead of `.hook-tools`, accepts an optional
   `v` before the version, and prints a `fix:` install command for each missing or drifted tool.
   `--tools` runs only that check.
3. `make doctor` runs `hooks-doctor.sh --tools` before the shift-left doctor and fails if either
   does. `make dev-setup` prints the install command for each tool that is missing or differs.
4. The workflows keep their own pins (editing `.github/workflows` is outside this goal); a unit
   test fails when a workflow pins a different version than `tools.versions`.

Out of scope: having the workflows read `tools.versions` (needs a workflow edit), and deleting
the now unused `.hook-tools` (outside the paths this goal may touch).

## Verification Strategy

| Criterion                                        | Evidence                                                              | How                          |
| ------------------------------------------------ | --------------------------------------------------------------------- | ---------------------------- |
| CI pins the versions in `tools.versions`         | `test_every_ci_pinned_tool_has_the_version_in_tools_versions`         | `pytest tests/unit` in CI    |
| No pinned tool is silently left unchecked        | `test_every_pinned_tool_is_checked_against_ci_or_marked_local_only`   | `pytest tests/unit` in CI    |
| Doctor fails on a missing hook tool              | `test_doctor_fails_on_a_missing_hook_tool` (stub-only PATH)           | `pytest tests/unit` in CI    |
| Doctor fails on a different version              | `test_doctor_fails_on_a_different_version`, longer-version guard      | `pytest tests/unit` in CI    |
| `make doctor` and `make dev-setup` run the check | `test_make_target_runs_the_tool_check`, `exit $$rc` in `doctor`       | `pytest tests/unit` in CI    |
| Existing hooks-doctor scenarios still hold       | `scripts/test-hooks-doctor.sh` 8 passed                               | `unit-tests` hook            |
| The artifact chain is intact                     | This PR carries this plan with this section                           | The `Artifact Chain` check   |

Tools checked against CI: terraform, tflint, helm, kubectl, kubeconform, kustomize, yq, uv
(workflows) and mkdocs (`requirements.txt`, which CI installs). Local only, no CI pin:
terraform-docs.
