# Plan: a DORA window that Prometheus can hold (#3932)

| | |
|---|---|
| Issue | #3932 (AC-BETA-05, epic #3229) |
| Milestone | 0.5 Self-serve delivery |
| Track | `cluster`, access `fawkes-dev-aks` |
| Planned by | Claude Code, Opus 5.6, read-only on the cluster |
| Sign-off | @paruff: window decided (7 days, 1 January 2027); the plan itself is signed off by merging it |

## Objective

Every DORA value read from Prometheus covers a full window of stored data, and its name states that window.

## Why

The rules read 30 days. Measured on 1 January 2027, Prometheus grows about 1.1 GB a day under a 16 GB cap, so it
holds about 14 days. The 30-day values can never be complete. The owner chose a shorter window over a larger volume
(#3932, 1 January 2027).

## Decisions

1. **Window length: 7 days** (owner, 1 January 2027). The rules look 5 days past the window to tell a new series from
   an old one, so 10 days does not fit:

   | Window | History needed | Fits in about 14 days | Complete from |
   |---|---|---|---|
   | 7 days | 12 days | Yes, 2 days spare | 10 January 2027 |
   | 10 days | 15 days | No, unless the 5 days becomes 2 (then 12) | 10 January 2027, with that change |

   Seven also covers each weekday once. Shortening the 5 days means a series silent for over 2 days counts as new, so
   its old syncs count again.
2. **Consequence: quiet services go blank.** With no production deploy or incident in the window, a service has no
   failure rate or recovery time. The only production recovery so far (`invoices`, 31 December) leaves a 7-day window
   on 7 January. The owner accepts that recovery as AC-BETA-05 evidence (1 January 2027), so a dashboard screenshot for AC-BETA-05 has to be taken within a week of the events it shows.

## Scope

In: the 22 `dora:*` rules in `platform/apps/prometheus/rules/dora.yml` with `30d` in their name that read Prometheus
history, their copy in `prometheus-application.yaml`, and everything that reads them.

Out: lead time from GitHub (`fawkes_service_change_lead_time_hours`) and the two `dora:fawkes_repo_*` rules. GitHub
keeps that history, so they stay at 30 days and their panels say so. Also out: volume size, and
`backstage-postgres-ca-rule.yaml`, which reads 30 days for another purpose and needs its own look.

## Tasks

New names are added beside the old ones first, so the nightly check, which reads two of these rules by name and gates
releases, never finds one missing. Each task is one PR of at most 5 files and under 400 lines. Each adds its failing
test first.

| # | Task | Files | Depends on |
|---|---|---|---|
| 1 | Add the new-window rules for syncs, deploys, frequency and failure rate, in their own group `dora-metrics-7d` | `dora.yml`, `prometheus-application.yaml`, `dora_rules_test.yml`, this plan | #4072 merged |
| 2 | Add them for run time, incidents, recovery time and availability | the same, plus `test_dora_rules_and_dashboards.py` | 1 |
| 3 | Move the dashboard to the new names, titles and default time range, and the member journeys, which read those names from it. `validate-dora-dashboard.sh` checks an old dashboard file that is not deployed, so it stays | `dora-metrics-dashboard-configmap.yaml`, `member_journeys/dora.py`, `test_dora_rules_and_dashboards.py`, `test_journey_dora.py`, this plan | 2, live |
| 4 | Move the nightly check to the 7-day frequency and failure rate rules; a week with 0 deploys has no failure rate and passes | `validate-golden-path-dora.sh`, `test_golden_path_dora_plane.py`, this plan | 2, live |
| 5 | Remove the 30-day rules; set `retention` to the history needed plus a day; update `docs/METRICS.md` | `dora.yml`, `prometheus-application.yaml`, both promtool tests, `docs/METRICS.md` | 3 and 4, live |
| 6 | `DoraHistoryTooShort` (severity `info`): alert when the oldest sample is under 12 days old | `dora.yml`, `prometheus-application.yaml`, `dora_rules_test.yml`, this plan | 1 |

Tasks 1, 2, 5 and 6 change an Argo CD `Application`. Signing off this plan approves those edits; each PR is still
reviewed.

## Acceptance criteria

1. No `dora:*` rule or panel reads more Prometheus history than the cluster holds.
2. Each panel title states the window of the value it shows.
3. The nightly `golden-path-verification` run stays green through every task.
4. The alert fires in a promtool test when history is too short, and is quiet on the cluster once it is not.

## Verification Strategy

`promtool test rules` and the unit tests, failing first, for every rule change. After each deploy, compare the new
values with a direct count over the same window on `fawkes-dev-aks` (read-only) and link the result on #3932.
Criterion 3 links the scheduled runs. Criterion 2 links a dashboard screenshot.

Follow-up to task 3 (#4078): a unit test holds the deployment frequency colours to per-day limits, and the lead time
panels to naming every service measured.

## Rollback

Tasks 1 to 4 and 6: revert the PR. The old rules still run, so nothing is lost. After task 5 a revert restores the
30-day rules, but a shorter `retention` has already deleted older samples.
