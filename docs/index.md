# Platform Status

> **Machine-generated. Do not hand-edit.** Produced by `scripts/generate-platform-status.sh`
> from the latest `scripts/validate-golden-path-*.sh` reports. Regenerated nightly and
> on-demand by `.github/workflows/golden-path-verification.yml`.
>
> Last run: 2027-01-02T11:30:10Z — [workflow run](https://github.com/uFawkes/fawkes/actions/runs/53291076118)

| Plane | Status | Passed / Total | Last Checked |
|---|---|---|---|
| devex (java-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T11:15:28Z |
| devex (nodejs-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T11:16:10Z |
| devex (python-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T11:16:52Z |
| dora | 🟢 all passed | 3/3 | 2027-01-02T11:28:33Z |
| gitops (java-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:15:31Z |
| gitops (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:16:13Z |
| gitops (python-fawkes-path) | 🟢 all passed | 10/10 | 2027-01-02T11:28:19Z |
| observability (java-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:15:42Z |
| observability (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:16:24Z |
| observability (python-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:17:05Z |
| pipeline (java-fawkes-path) | 🟢 all passed | 9/9 | 2027-01-02T11:15:45Z |
| pipeline (nodejs-fawkes-path) | 🟢 all passed | 9/9 | 2027-01-02T11:16:27Z |
| pipeline (python-fawkes-path) | 🟢 all passed | 9/9 | 2027-01-02T11:21:45Z |
| progressive-delivery | 🟢 all passed | 7/7 | 2027-01-02T11:17:20Z |
| resources (java-fawkes-path) | 🟢 all passed | 5/5 | 2027-01-02T11:15:47Z |
| resources (nodejs-fawkes-path) | 🟢 all passed | 5/5 | 2027-01-02T11:16:29Z |
| resources (python-fawkes-path) | 🟢 all passed | 7/7 | 2027-01-02T11:17:13Z |
| security (java-fawkes-path) | 🟢 all passed | 4/4 | 2027-01-02T11:15:50Z |
| security (nodejs-fawkes-path) | 🟢 all passed | 4/4 | 2027-01-02T11:16:32Z |
| security (python-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T11:28:30Z |

## Nightly suites

One row per suite and environment, from each suite's newest `reports/suite-<suite>-<environment>-*.json`
(#3417). A suite with no report shows no data, never green. The last column marks the last 7 nights,
oldest first (🟢 passed, 🔴 failed or tested nothing, ⚪ no run); the weekly acceptance suite gets one mark.

| Suite | Environment | Result | Passed | Failed | Skipped | Run | Finished | Last 7 nights |
|---|---|---|---|---|---|---|---|---|
| golden-path-verification | staging | 🟢 passed | 129 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53289571916) | 2027-01-02T11:29:20Z | 🔴🔴🔴🟢🔴⚪🟢 |
| aks-smoke | staging | 🟢 passed | 32 | 0 | 7 | [run](https://github.com/uFawkes/fawkes/actions/runs/53242413376) | 2027-01-02T03:31:46Z | 🔴🔴🔴🟢🟢🟢🟢 |
| release-gate-lan | dev | 🔴 tested nothing | 0 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53290744308) | 2027-01-02T11:29:02Z | 🔴🔴🟢🟢🔴🟢🔴 |
| lan-smoke-report | dev | 🔴 failed | 1 | 124 | 5 | [run](https://github.com/uFawkes/fawkes/actions/runs/53242763324) | 2027-01-02T03:35:02Z | 🔴🔴🟢🟢🔴🟢🔴 |
| golden-path-acceptance | staging | 🔴 failed | 19 | 3 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/52236563533) | 2026-12-28T06:06:11Z | 🔴 week of 2026-12-28 |
| member-journeys | — | ⚪ no data | | | | | never | |
| recovery-checks | k3s-lan | 🔴 tested nothing | 0 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53243561943) | 2027-01-02T03:55:32Z | 🟢🟢🟢🟢🔴🔴🔴 |
| recovery-checks | staging | 🟢 passed | 2 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53243561943) | 2027-01-02T03:55:16Z | 🟢🟢🟢🟢🟢🟢🟢 |

## What this replaces

Prior to this, `docs/BACKLOG.md`'s per-phase status tables were hand-typed and
drifted from reality in both directions (see the Phase 2 audit this file's
generation was born from). This page is the single source of truth for
"is it actually working right now" - `BACKLOG.md` should link here, not
duplicate a status claim.
