# Plan: DORA rules that match their names

From the repository audit of 2026-11-28 (finding 5). Behaviour tests in CI
are tracked in #2440.

## Approach

- Lead time reads `increase(...[30d])`, not buckets since Tekton started.
- `dora:fdrt_hours:p50_30d` keeps its name (shared with uFawkesObs) but is
  labelled "current outage age" everywhere people read it.

## Verification Strategy

- `pytest tests/unit/test_dora_rules_and_dashboards.py`.
- `promtool test rules` (Docker): old slow builds do not affect the 30-day value.

## Follow-up to #2461 (PR #2485)

- Lead time adds the starting value of a series born inside the window.
- Retention is 35 days; outage age has no DORA performance bands.
- The `promtool-test-rules` hook runs the rule tests in CI's Platform layer.

Verification: `pre-commit run promtool-test-rules --all-files` covers a single
run, runs older than 30 days and a scrape gap at the window start.

## Follow-up: recovery time per service (#3671)

`dora:fdrt_hours:avg30d_by_app` existed, but no per-service panel read it, and the DORA journey
(`tests/acceptance/member_journeys/dora.py`) accepted `dora:outage_age_hours:current_by_app` as "time to restore".

- New panel in the per-service row, "Failed Deployment Recovery Time by service (hours)", reads
  `dora:fdrt_hours:avg30d_by_app{name=~"($app)(-staging|-prod)?"}`. Its description and empty text say it stays empty
  until a change-caused incident has cleared. "Current Outage Age by service (hours)" keeps its own panel and name.
- The journey's "time to restore" now needs `dora:fdrt_hours:avg30d_by_app`; a dashboard with only outage age fails it.
- No recording rule changes. Tests: `tests/unit/test_dora_rules_and_dashboards.py`, `tests/unit/test_journey_dora.py`
  (2 failed first, 49 pass). Still needed: a screenshot of the panel with one service chosen.
