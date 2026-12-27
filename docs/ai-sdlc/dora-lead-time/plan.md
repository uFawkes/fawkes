# Plan: measure change lead time from commit to production

**PRD:** [`../../prd/active.md`](../../prd/active.md) FR-5 | **Related:** #3671, #3179 |
**Status:** Batch 1 is in the pull request that adds this plan. Batch 2 waits for the owner's answers below.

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
   - **Start:** that service commit, or the first commit of its pull request (question 1).
   - A change with no production deployment is left out and counted as waiting, never as zero.
3. **Switch the panels** to the new series once it has 30 days of data, and keep pipeline run
   time beside it under its own name.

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

| ID | Question | Suggestion |
| --- | --- | --- |
| L1 | Start at the first commit of the pull request, or at the commit merged to `main`? | First commit, as FR-5 says. It includes review time |
| L2 | Which services first? | `python-fawkes-path` alone, until its number matches a hand count |

## Not checked yet

- Where the sync time is best read from (the Argo CD API, the Application's own status, or a
  metric), and whether the service may read it. Batch 2 starts by finding out.
- Whether short SHAs stay unique enough in the golden-path repos.

## Verification Strategy

- **Batch 1:** `tests/unit/test_dora_rules_and_dashboards.py` fails if a panel that shows
  `dora:lead_time_hours:*` is titled lead time, or doesn't say it stands in for it.
- **Batch 2:** unit tests with made-up promotions: a normal change, one never promoted, a rollback,
  and two changes promoted together. Then compare the published number with a hand count of five real
  production promotions. They must agree to the minute.
- **Batch 3:** the same dashboard test, turned round: a panel titled lead time must use the new series.
