# Platform Status

> **Machine-generated. Do not hand-edit.** Produced by `scripts/generate-platform-status.sh`
> from the latest `scripts/validate-golden-path-*.sh` reports. Regenerated nightly and
> on-demand by `.github/workflows/golden-path-verification.yml`.
>
> Last run: 2026-12-31T17:39:39Z — [workflow run](https://github.com/uFawkes/fawkes/actions/runs/53010074328)

| Plane | Status | Passed / Total | Last Checked |
|---|---|---|---|
| devex (java-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T17:26:30Z |
| devex (nodejs-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T17:25:48Z |
| devex (python-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T17:27:14Z |
| dora | 🟢 all passed | 3/3 | 2026-12-31T17:38:55Z |
| gitops (java-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:26:33Z |
| gitops (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:25:50Z |
| gitops (python-fawkes-path) | 🟢 all passed | 10/10 | 2026-12-31T17:38:41Z |
| observability (java-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:26:43Z |
| observability (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:26:01Z |
| observability (python-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:27:28Z |
| pipeline (java-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T17:26:47Z |
| pipeline (nodejs-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T17:26:04Z |
| pipeline (python-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T17:32:07Z |
| progressive-delivery | 🟢 all passed | 7/7 | 2026-12-31T17:27:42Z |
| resources (java-fawkes-path) | 🟢 all passed | 5/5 | 2026-12-31T17:26:49Z |
| resources (nodejs-fawkes-path) | 🟢 all passed | 5/5 | 2026-12-31T17:26:06Z |
| resources (python-fawkes-path) | 🟢 all passed | 7/7 | 2026-12-31T17:27:34Z |
| security (java-fawkes-path) | 🟢 all passed | 4/4 | 2026-12-31T17:26:55Z |
| security (nodejs-fawkes-path) | 🟢 all passed | 4/4 | 2026-12-31T17:26:09Z |
| security (python-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T17:38:53Z |

## Nightly suites

One row per suite and environment, from each suite's newest `reports/suite-<suite>-<environment>-*.json`
(#3417). A suite with no report shows no data, never green. The last column marks the last 7 nights,
oldest first (🟢 passed, 🔴 failed or tested nothing, ⚪ no run); the weekly acceptance suite gets one mark.

| Suite | Environment | Result | Passed | Failed | Skipped | Run | Finished | Last 7 nights |
|---|---|---|---|---|---|---|---|---|
| golden-path-verification | staging | 🔴 failed | 270 | 22 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53008069332) | 2026-12-31T17:39:13Z | 🟢🟢🔴🔴🔴🟢🔴 |
| aks-smoke | staging | 🟢 passed | 32 | 0 | 7 | [run](https://github.com/uFawkes/fawkes/actions/runs/52941658464) | 2026-12-31T09:42:39Z | 🟢⚪🔴🔴🔴🟢🟢 |
| release-gate-lan | dev | 🔴 tested nothing | 0 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52893335568) | 2026-12-31T03:22:57Z | 🔴⚪🔴🔴🟢🟢🔴 |
| lan-smoke-report | dev | 🔴 failed | 97 | 15 | 18 | [run](https://github.com/uFawkes/fawkes/actions/runs/52896308194) | 2026-12-31T03:47:25Z | 🔴⚪🔴🔴🟢🟢🔴 |
| golden-path-acceptance | staging | 🔴 failed | 19 | 3 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52236563533) | 2026-12-28T06:06:11Z | 🔴 week of 2026-12-28 |
| member-journeys | — | ⚪ no data | | | | | never | |
| recovery-checks | k3s-lan | 🔴 failed | 1 | 1 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52897129395) | 2026-12-31T05:09:39Z | ⚪⚪🟢🟢🟢🟢🔴 |
| recovery-checks | staging | 🟢 passed | 2 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52897129395) | 2026-12-31T05:08:40Z | ⚪⚪🟢🟢🟢🟢🟢 |

## What this replaces

Prior to this, `docs/BACKLOG.md`'s per-phase status tables were hand-typed and
drifted from reality in both directions (see the Phase 2 audit this file's
generation was born from). This page is the single source of truth for
"is it actually working right now" - `BACKLOG.md` should link here, not
duplicate a status claim.
