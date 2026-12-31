---
name: dora-metrics
description: "Define, compute and report the six DORA metrics (2025 definitions) in code, dashboards and reporting"
when_to_use:
- working on metrics collection, dashboards or reporting
- writing code that tracks deployment frequency, lead time, change failure rate, recovery time or rework rate
when_not_to_use:
- checking DORA recording rules against a live Prometheus (use dora-metrics-validate)
- linting PromQL rule files (use promql-rule-audit)
inputs:
  metric:
    type: string
    description: which of the six DORA metrics the work concerns
  data_source:
    type: string
    description: git tags, CI deployment events, GitHub issues or git history
outputs:
  implementation:
    type: code
    description: metric calculation or report following the implementation patterns
  metrics_doc:
    type: diff
    description: matching change to docs/METRICS.md when a definition changes
escalation: If a requested definition differs from the 2025 DORA one or the template's documented one, say which you are using and ask before changing docs/METRICS.md
---

# DORA Metrics Skill

## When to activate

When working on metrics collection, dashboards, reporting, or any code that tracks
deployment frequency, lead time, change failure rate, failed deployment recovery time,
or rework rate.

## The six DORA metrics (2025 definitions)

**Deployment Frequency** — How often the team deploys to production.
Elite: on-demand (multiple times/day). High: daily to weekly.

**Lead Time for Changes** — DORA definition: time from first commit to production deployment.
Elite: < 1 hour. High: < 1 day.
In this repo, `docs/METRICS.md` measures change lead time as how long the Tekton pipeline ran
(`dora:lead_time_hours:p50_30d`), which leaves out review, waiting and production promotion.

**Change Failure Rate** — % of deployments causing incidents requiring hotfix.
Elite: 0–5%. High: 5–10%.

**Failed Deployment Recovery Time** — (renamed from MTTR in 2025)
Time to recover from a failed deployment. Elite: < 1 hour. High: < 1 day.

**Rework Rate** — (new in 2025) % of work that re-does previously completed work.
Target: < 10%. > 20%: stop features, update AGENTS.md.

**Reliability** — (new quasi-metric 2025) System stability under AI-accelerated delivery.
Monitor: change failure rate trend over 90 days of AI adoption.

## Implementation patterns

- Calculate deployment frequency from git tags or CI deployment events, not commit frequency
- Lead time: say which definition a number uses (see above)
- Rework rate: this template measures lines substantially changed or reverted within the
  period as a % of total lines authored, using `git log --numstat` (see
  `scripts/weekly-metrics.sh`). Run that script for the current value.
- FDRT: time from incident label on issue to `resolved` label, rolling average

## Process

1. Pick the metric's 2025 definition from "The six DORA metrics", and note where the template's own definition differs.
2. Compute it as "Implementation patterns" says for that metric.
3. If uFawkesObs is running, send the result as "Connecting to uFawkesObs" describes.

## Connecting to uFawkesObs

If uFawkesObs is running, write metrics to OTEL endpoint:
`OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318`
Use `gen_ai.*` spans for AI-assisted work attribution.
