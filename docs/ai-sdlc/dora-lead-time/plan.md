# Plan: measure change lead time from commit to production

**PRD:** [`../../prd/active.md`](../../prd/active.md) FR-5 | **Related:** #3671, #3179 |
**Status:** Batch 1 is in the pull request that adds this plan. Batch 2 has started: the calculation is in
`services/dora-metrics/app/lead_time.py` and `GitHubCollector.read_lead_time_inputs()` reads main's
history and the merged pull requests (#3892). `app/prod_syncs.py` turns the production Application's sync
history into the syncs. `app/service_lead_time.py` publishes `fawkes_service_change_lead_time_hours`, the
median over changes deployed in the last 30 days (`tests/test_service_lead_time.py`); it needs the access in
pull request 3909. It matches the hand checks (#3671, 30 Dec), and batch 3 moves the panels to it.
Five promotions on the fixed image are not there yet: two changes are timed.

## Problem

DORA's change lead time runs from a commit reaching version control to that change running in
production. `dora:lead_time_hours:*` records how long the Tekton pipeline ran. It leaves out
review, waiting and the production promotion, so it can read minutes when the real time is days.

## Batches

1. **Say what the number is.** Rename the four panels to "Pipeline Run Time", say in each
   description that it stands in for lead time, and correct `docs/METRICS.md`. The series keep
   their names, because renaming them drops 30 days of history and touches the live rules.
2. **Measure it.** Extend `services/dora-metrics`, which already reads GitHub for this repo's own
   numbers, to publish one lead time per change for each golden-path service:
   - **End:** when Argo CD finished syncing the production app to the promoted revision. The PRD
     rules out using merge time (section 8).
   - **Link:** the production promotion commit names the image tag, and the tag is the service
     commit's short SHA (`platform/apps/tekton/golden-path-pipeline.yaml`).
   - **Start:** the first commit of its pull request (L1, answered).
   - **Access (owner, 29 Dec):** Kubernetes RBAC, not an Argo CD token: `get` on the measured production
     Application only (`platform/apps/dora-metrics/rbac.yaml`, `tests/unit/test_dora_metrics_rbac.py`).
   - A change with no production deployment is left out and counted as waiting, never as zero.
3. **Switch the panels** to the new series and keep pipeline run time under its own name. The
   owner asked for this on 30 December, before 30 days of data: the panels say they cover
   `python-fawkes-path` only and that few deploys move the median. Pipeline run time has its own row.

## Follow-up: one service fills every per-service panel (#3671)

Since #3115 Argo CD's apps are `<service>-staging` and `<service>-prod`, while
`dora:lead_time_hours:p50_30d_by_app` names the service alone (from `<service>-pipeline`). So the
dashboard's Service variable listed apps, and choosing one never filled the run-time panel.

- The variable still reads `label_values(argocd_app_sync_total, name)` and its regex keeps the service:
  `/^(.+?)(?:-staging|-prod)?$/`.
- Each per-service query matches `name=~"($app)(-staging|-prod)?"`, so staging and production stay
  separate lines and the run-time line (no suffix) shows too. `$app` stays in every query
  (`tests/unit/test_journey_dora.py` looks for it).
- The run-time panel says every language runs through the one `python-fawkes-path-pipeline` today, so
  it shows `python-fawkes-path` for all of them. No recording rule changes.
- Test: `tests/unit/test_dora_rules_and_dashboards.py` (7 cases failed first). Still needed: a
  screenshot of the dashboard with one service chosen.

## Questions for the owner

| ID | Question | Suggestion | Owner's answer |
| --- | --- | --- | --- |
| L1 | Start at the first commit of the pull request, or at the commit merged to `main`? | First commit, as FR-5 says. It includes review time | First commit of the pull request (#3671, comment of 2026-12-27; Slack #fawkes-lfo-duet, 2026-12-28 10:35: "lead time from a PR's first commit to production sync") |
| L2 | Which services first? | `python-fawkes-path` alone, until its number matches a hand count | `python-fawkes-path` first (same comment and message: "python-fawkes-path first"). `invoices-fawkes-path` added on 1 January 2027, with `get` on its production Application, so one service fills every per-service DORA panel. Hand count for it: 3.05 h, one change (#3671) |
| L3 | Should the first-ever production sync only set a starting point and time nothing? It carried 12 of 17 changes after a 27 to 95 day wait, so the median read 652 hours | Yes | Yes (#3671, comment of 2026-12-29). `prod_syncs()` marks the oldest sync in the history as the baseline whether its id is 0 or not (`tests/test_prod_syncs.py`) |

## Batch 2: the calculation

`lead_times()` takes main's history (oldest first), the merged pull requests (their merge commit and
first-commit time) and the production syncs (image tag and sync time). A sync deploys every change
merged at or before its commit; each change counts once, at the first sync that reaches it. A rollback
to an older image, and a redeploy of one already seen, add nothing. A change not yet deployed is listed
as waiting. An image tag that matches no commit on main, or more than one, is an error. No cluster
data is needed to calculate; the inputs are passed in.

## Not checked yet

- The sync time and gitops revision come from the Application's `status.history` (checked on AKS, 29 Dec).
  It keeps only about ten syncs, so the service must read it often. Whether it reads through the Kubernetes
  API (RBAC) or the Argo CD API (a token) is not decided; either needs the owner.
- Whether short SHAs stay unique enough in the golden-path repos.

## Verification Strategy

- **Batch 1:** `tests/unit/test_dora_rules_and_dashboards.py` fails if a panel that shows
  `dora:lead_time_hours:*` is titled lead time, or doesn't say it stands in for it.
- **Batch 2:** unit tests with made-up promotions: a normal change, one never promoted, a rollback,
  and two changes promoted together (`services/dora-metrics/tests/test_lead_time.py`, 6 failed first,
  then passed), and of the GitHub reader with recorded responses
  (`services/dora-metrics/tests/test_lead_time_inputs.py`, 9 failed first). Then compare the published number with a hand count of five real
  production promotions. They must agree to the minute.
- **Batch 3:** `tests/unit/test_dora_rules_and_dashboards.py`: a panel titled Change Lead Time must use
  the new series, and pipeline run time keeps its own row (6 failed first, then passed).
  The queries also require `exported_service`, because a second collection path sent the series without it
  (5 failed first).
