# Platform Status

> **Machine-generated. Do not hand-edit.** Produced by `scripts/generate-platform-status.sh`
> from the latest `scripts/validate-golden-path-*.sh` reports. Regenerated nightly and
> on-demand by `.github/workflows/golden-path-verification.yml`.
>
> Last run: 2026-12-31T09:39:49Z — [workflow run](https://github.com/uFawkes/fawkes/actions/runs/52941306480)

| Plane | Status | Passed / Total | Last Checked |
|---|---|---|---|
| devex (java-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T03:29:43Z |
| devex (nodejs-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T03:30:30Z |
| devex (python-fawkes-path) | 🟡 partial | 3/5 | 2026-12-31T03:31:13Z |
| dora | 🟢 all passed | 2/2 | 2026-12-31T03:31:41Z |
| gitops (java-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:29:46Z |
| gitops (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:30:33Z |
| gitops (python-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:31:16Z |
| observability (java-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:29:57Z |
| observability (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:30:44Z |
| observability (python-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:31:27Z |
| pipeline (java-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T03:30:00Z |
| pipeline (nodejs-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T03:30:47Z |
| pipeline (python-fawkes-path) | 🟢 all passed | 9/9 | 2026-12-31T03:31:30Z |
| progressive-delivery | 🟢 all passed | 7/7 | 2026-12-31T03:31:41Z |
| resources (java-fawkes-path) | 🟢 all passed | 5/5 | 2026-12-31T03:30:02Z |
| resources (nodejs-fawkes-path) | 🟢 all passed | 5/5 | 2026-12-31T03:30:49Z |
| resources (python-fawkes-path) | 🟢 all passed | 7/7 | 2026-12-31T03:31:34Z |
| security (java-fawkes-path) | 🟢 all passed | 4/4 | 2026-12-31T03:30:08Z |
| security (nodejs-fawkes-path) | 🟢 all passed | 4/4 | 2026-12-31T03:30:52Z |
| security (python-fawkes-path) | 🟢 all passed | 8/8 | 2026-12-31T03:31:40Z |

## Nightly suites

One row per suite and environment, from each suite's newest `reports/suite-<suite>-<environment>-*.json`
(#3417). A suite with no report shows no data, never green. The last column marks the last 7 nights,
oldest first (🟢 passed, 🔴 failed or tested nothing, ⚪ no run); the weekly acceptance suite gets one mark.

| Suite | Environment | Result | Passed | Failed | Skipped | Run | Finished | Last 7 nights |
|---|---|---|---|---|---|---|---|---|
| golden-path-verification | staging | 🟢 passed | 126 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52894196079) | 2026-12-31T03:32:00Z | 🟢🟢🔴🔴🔴🟢🟢 |
| aks-smoke | staging | 🟢 passed | 32 | 0 | 7 | [run](https://github.com/uFawkes/fawkes/actions/runs/52941134752) | 2026-12-31T09:38:54Z | 🟢⚪🔴🔴🔴🟢🟢 |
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
