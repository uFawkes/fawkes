# CI optimization plan

For #2397. Evidence: [`baseline.md`](baseline.md) and
[`mapping.md`](mapping.md); before and after minutes for #3677 are in [`after.md`](after.md). Every change under `.github/workflows/` needs the
maintainer's approval first (`AGENTS.md` §6), and so does the `AGENTS.md` edit
in item 5.

## Changes, ranked

Savings are estimates in runner minutes per 30 days, from the baseline.

| # | Change | Saves | Risk |
|--:|---|--:|---|
| 1 | On PRs and pushes to main, run Terraform Checks only when a `*.tf` file, `infra/**`, `.tflint.hcl` or the workflow changes; also nightly. [#3677](https://github.com/uFawkes/fawkes/issues/3677) reverses the earlier "always on main" | ~350 on PRs, plus ~1,900 on main (#3677's estimate) | Low. The nightly run catches faults no path shows; Merge gate stops a red PR |
| 2 | ~~CodeQL: drop `java-kotlin` and `ruby`~~ **Not doing** (maintainer, 2026-11-28): the `java-service` template skeleton ships to new services, and the minutes are free and parallel | 0 | – |
| 3 | IDP E2E on PRs only when what it deploys changes; schedule daily, not every 6 h. On pushes to main too, with the same path list ([#3770](https://github.com/uFawkes/fawkes/issues/3770)) | ~650, plus every push to main that touches none of its paths | Medium. The path list must be complete: `tests/unit/test_idp_e2e_paths.py` fails if a step builds, applies or runs a path it doesn't list. The daily run is the net. Not a required check, and Merge gate runs on PRs only, so nothing waits for it |
| 4 | Service tests: only changed services (all when `common` or the workflow changes); drop the per-service Ruff steps | ~80 | Low. Main runs all |
| 5 | Pin uFawkesPipe `v2.0.1` by SHA in four workflow calls and the hook `rev`; fix `AGENTS.md` and `docs/PR_STANDARD.md` | 0 | Low (see the mapping) |
| 6 | Remove the DORA wrapper jobs around policy enforcement; keep those around the CI guard until [uFawkesPipe#329](https://github.com/paruff/uFawkesPipe/issues/329) | ~5 | Low |
| 7 | Delete `reusable-policy.yml` | 0 | None found: no caller |
| 8 | Delete `security-plane-adoption.yml` and correct `docs/security-plane/` | 0 | Approved. Three service templates and `docs/security-plane/` point at it and need a replacement |
| 9 | Make `smart-alerting-ci.yml` call the Python golden path | 0 | Low. Needs a `platforms` input: the golden path builds `arm64` with no QEMU step |
| 10 | Delete `golden-path-acceptance-tests.yml` ([#3677](https://github.com/uFawkes/fawkes/issues/3677), owner goal 2026-12-29, in place of waiting for #2439). `golden-path-verification.yml` runs the same `scripts/validate-golden-path-*.sh` nightly, with the same `GOLDEN_PATH_KUBECONFIG`, for all three golden paths; the acceptance run covers only Python, weekly. Two PRs: the status page and nightly issues stop following it, then the workflow and its tests go | Weekly runs | Low. Not a required check; `test_nightly_issues.py` and `test_platform_status_page.py` keep the followed list and the suites in step |
| 11 | Python Service Coverage only when `services/**` or another file its tests read changes, on PRs and main (#3677) | up to ~1,100 per 14 days, as #3677 estimates | Medium. Merge gate passes a skipped job, so `tests/unit/test_service_coverage_filter.py` checks the path list. Verify as items 1, 3 and 4 |
| 12 | Pre-commit Validation runs on PRs and by hand, not on pushes to main ([#3769](https://github.com/uFawkes/fawkes/issues/3769), from #3677) | ~950 per 14 days, as #3677 estimates | Low. Two PRs that pass apart and break a hook together show on the next PR that touches those files. PRs share the hook caches saved on main, so start the workflow by hand on main after `.pre-commit-config.yaml` changes |
| 13 | Detect Bootstrap Drift runs daily and by hand, not on pushes to main ([#3809](https://github.com/uFawkes/fawkes/issues/3809); owner approved the workflow edit, 2026-12-28). A push run compared Git with the cluster before Argo CD had synced and went red on the change itself | a few per week | Low. Real drift shows on the next daily run, a day later at most. `tests/unit/test_detect_bootstrap_drift_triggers.py` keeps the triggers |
| 14 | A new push to a PR cancels that PR's older run of Service Python Tests, Security & Terraform Validation and Platform Policy Enforcement; runs on main, schedule and by hand each get a group of their own and always finish ([#3771](https://github.com/uFawkes/fawkes/issues/3771)) | Minutes of superseded PR runs | Low. Merge gate reads only the PR's current head commit, so a cancelled older run never counts; none of the three is a required check |
| 15 | Delete `phase-completion-verification-check.yml` ([#3677](https://github.com/uFawkes/fawkes/issues/3677), owner goal 2026-12-29). It only printed an advisory warning when a PR named an issue but linked no run, and never failed; nothing requires or reads it. Done with item 10's deletion | One short job per PR event | None. Not a required check |
| 16 | Delete `opencode.yml`, the `/oc` comment trigger ([#3677](https://github.com/uFawkes/fawkes/issues/3677); owner, 2026-12-30). Its last 100 runs were all skipped. OpenCode run outside GitHub Actions and the `opencode` routing label are unaffected | Skipped runs only | None. Not a required check, and no other file calls it |

Items 1, 3 and 4 save about 1,100 of 5,389 minutes (20%). Median PR feedback is
set by the slowest check, now the security job, E2E, CodeQL and Code Quality
at 2 to 5 minutes each; items 1 and 3 take the security job and E2E off most PRs; CodeQL and Code Quality still run.

Not planned: merging the two gitleaks and Trivy runs. Moving the uFawkesPipe
scan onto every PR would cost more minutes than it saves until
[uFawkesPipe#323](https://github.com/paruff/uFawkesPipe/issues/323) lets one
call replace both.

## When each check runs

| Event | Runs |
|---|---|
| Pull request | Required checks, commit and size gates, and anything whose paths changed |
| Push to main | The PR checks without the path filter of item 4; items 1, 3 and 11 keep theirs (#3677, #3770). PR-only gates (artifact chain, commit lint, PR size, Main CI Gate, and Pre-commit Validation from item 12) do not run |
| Schedule | E2E daily; golden-path verification daily; CodeQL weekly; accessibility daily as now |

## Upstream

[#322](https://github.com/paruff/uFawkesPipe/issues/322) (defect),
[#323](https://github.com/paruff/uFawkesPipe/issues/323),
[#324](https://github.com/paruff/uFawkesPipe/issues/324),
[#325](https://github.com/paruff/uFawkesPipe/issues/325),
[#326](https://github.com/paruff/uFawkesPipe/issues/326),
[#327](https://github.com/paruff/uFawkesPipe/issues/327),
[#329](https://github.com/paruff/uFawkesPipe/issues/329).

## Verification Strategy

One small PR per item.

- **Items 1, 3, 4 (a check runs less often):** on a throwaway branch, seed a
  fault in a filtered path (invalid HCL, a broken manifest that E2E applies, a
  failing service test) and link the red run in the PR. Then show an unrelated
  change skipping the step while the check still reports.
- **Item 3, the placeholder step (#3770):** the scheduled and push runs had a "Run full E2E suite (placeholder)" step that wrote an empty report and passed. It is removed; `test_no_step_is_a_placeholder` fails first and passes after. IDP E2E is not a required check, and the smoke report still feeds "Publish test results".
- **Item 3 on main (#3770):** the unit test fails first (3 of 4) and fails again when a listed path is removed. The PR's own run is a change to an input (the workflow). After the merge, link the next push to main that touches none of the paths, with no IDP E2E run, and the next one that does, with a run.
- **Items 4, 7, 8 (something is removed):** for Ruff, seed a lint fault in a
  service and link the red Code Quality run. For the deletions, link the search
  that shows no caller.
- **Item 8:** the deleted jobs only echoed, so nothing needs a seeded fault.
  `scripts/validate-security-plane.sh` no longer expects the file.
- **Item 6:** link a run whose log still shows `job-start` and `job-finish`
  from the called workflow.

- **Item 9:** the caller's paths do not include workflow files, so a throwaway PR that touches the service shows Test passing, and the next service change on main shows it building `amd64`, scanning and signing.
- **Item 12:** link a PR run that a seeded lint fault turns red. After the merge, the push to main starts no Pre-commit Validation run.
- **Item 10:** link a nightly verification run that runs all four scripts
  against a cluster.
- **Item 5:** the PR's own runs call the new SHA; Main CI Gate and the security
  scan pass.
- **Required checks:** neither name changes, so the ruleset stays as it is.
- **After:** two weeks after the last merge, measure again the same way and add
  the before and after figures to the baseline.
- **Item 14:** `tests/unit/test_workflow_pr_concurrency.py` checks each of the three workflows' `concurrency` block. Live: push twice to the PR within a minute and link the older run shown as cancelled, with the newer run on the same PR completing. Shown on #3871: its PR body links the cancelled run.
