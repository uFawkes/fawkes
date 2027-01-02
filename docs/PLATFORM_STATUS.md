# Platform Status

> **Machine-generated. Do not hand-edit.** Produced by `scripts/generate-platform-status.sh`
> from the latest `scripts/validate-golden-path-*.sh` reports. Regenerated nightly and
> on-demand by `.github/workflows/golden-path-verification.yml`.
>
> Last run: 2027-01-02T03:55:56Z — [workflow run](https://github.com/uFawkes/fawkes/actions/runs/53244898848)

| Plane | Status | Passed / Total | Last Checked |
|---|---|---|---|
| devex (java-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T03:11:16Z |
| devex (nodejs-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T03:12:01Z |
| devex (python-fawkes-path) | 🟡 partial | 3/5 | 2027-01-02T03:12:42Z |
| dora | 🟢 all passed | 3/3 | 2027-01-02T03:27:09Z |
| gitops (java-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:11:19Z |
| gitops (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:12:03Z |
| gitops (python-fawkes-path) | 🟢 all passed | 10/10 | 2027-01-02T03:26:55Z |
| observability (java-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:11:30Z |
| observability (nodejs-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:12:14Z |
| observability (python-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:12:56Z |
| pipeline (java-fawkes-path) | 🟢 all passed | 9/9 | 2027-01-02T03:11:33Z |
| pipeline (nodejs-fawkes-path) | 🟡 partial | 1/2 | 2027-01-02T03:12:16Z |
| pipeline (python-fawkes-path) | 🟢 all passed | 9/9 | 2027-01-02T03:17:37Z |
| progressive-delivery | 🟢 all passed | 7/7 | 2027-01-02T03:13:11Z |
| resources (java-fawkes-path) | 🟢 all passed | 5/5 | 2027-01-02T03:11:35Z |
| resources (nodejs-fawkes-path) | 🟢 all passed | 5/5 | 2027-01-02T03:12:18Z |
| resources (python-fawkes-path) | 🟢 all passed | 7/7 | 2027-01-02T03:13:03Z |
| security (java-fawkes-path) | 🟢 all passed | 4/4 | 2027-01-02T03:11:39Z |
| security (nodejs-fawkes-path) | 🟢 all passed | 4/4 | 2027-01-02T03:12:21Z |
| security (python-fawkes-path) | 🟢 all passed | 8/8 | 2027-01-02T03:27:07Z |

## Nightly suites

One row per suite and environment, from each suite's newest `reports/suite-<suite>-<environment>-*.json`
(#3417). A suite with no report shows no data, never green. The last column marks the last 7 nights,
oldest first (🟢 passed, 🔴 failed or tested nothing, ⚪ no run); the weekly acceptance suite gets one mark.

| Suite | Environment | Result | Passed | Failed | Skipped | Run | Finished | Last 7 nights |
|---|---|---|---|---|---|---|---|---|
| golden-path-verification | staging | 🔴 failed | 121 | 1 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53240281931) | 2027-01-02T03:27:28Z | 🔴🔴🔴🟢🔴⚪🔴 |
| aks-smoke | staging | 🟢 passed | 32 | 0 | 7 | [run](https://github.com/uFawkes/fawkes/actions/runs/53242413376) | 2027-01-02T03:31:46Z | 🔴🔴🔴🟢🟢🟢🟢 |
| release-gate-lan | dev | 🔴 tested nothing | 0 | 0 | 0 | [run](https://github.com/uFawkes/fawkes/actions/runs/53239480485) | 2027-01-02T03:03:31Z | 🔴🔴🟢🟢🔴🟢🔴 |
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
