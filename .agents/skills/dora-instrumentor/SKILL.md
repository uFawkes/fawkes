---
name: dora-instrumentor
description: Add DORA job timestamps, deployment events and lead-time capture to GitHub Actions workflows
license: MIT
compatibility: opencode
when_to_use:
- adding DORA metrics to a GitHub Actions workflow
- recording job timestamps, deployment events or lead time
when_not_to_use:
- writing a PromQL recording rule (use promql-rule-audit)
- instrumenting Tekton pipelines (use tekton-otel-instrument)
inputs:
  workflow_file:
    type: path
    description: .github/workflows file to instrument
outputs:
  workflow_file:
    type: path
    description: workflow with start and finish timestamps and, for deploy jobs, a deployment event
escalation: 'If a job cannot emit a finish timestamp with if: always(), report it instead of leaving the job uninstrumented'
---

# DORA Instrumentor — Fawkes

## Where DORA numbers come from

PromQL recording rules in `platform/apps/prometheus/rules/dora.yml` compute them (ADR-038).
`services/dora-metrics/` exposes repo-level `fawkes_repo_*` series from GitHub data. Read
those two before naming a metric.

## Process

1. Add start and finish timestamps to every job (see "Required DORA timestamps"); finish uses `if: always()`.
2. In deployment jobs add the deployment event; record lead-time start in the earliest job.
3. Run the commands under "Validate" and fix anything they report as missing.

## Required DORA timestamps

Every workflow job MUST have start and finish timestamps:

```yaml
steps:
  - name: DORA job start
    run: |
      echo "job-start:$(date -u +%Y-%m-%dT%H:%M:%SZ)"
      echo "sha:${{ github.sha }}"
      echo "workflow:${{ github.workflow }}"
      echo "job:${{ github.job }}"

  # ... actual steps ...

  - name: DORA job finish
    if: always()
    run: echo "job-finish:$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

## Deployment event format

For deployment jobs, emit a structured event:

```yaml
- name: Emit deployment event
  if: success() && github.ref == 'refs/heads/main'
  run: |
    echo "::deployment::"
    echo "service=${{ matrix.service }}"
    echo "environment=production"
    echo "commit_sha=${{ github.sha }}"
    echo "timestamp=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

## Lead time calculation

Lead time = `deploy_timestamp - first_commit_timestamp`

First commit timestamp is captured in the earliest workflow job. The deployment
timestamp is captured when ArgoCD reports sync complete.

```yaml
- name: Record lead time start
  if: github.event_name == 'push'
  run: |
    echo "lead-time-start=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$GITHUB_ENV"
```

## Validate

```bash
# Check all workflows have DORA timestamps
for f in .github/workflows/*.yml; do
  grep -q "DORA job start" "$f" || echo "MISSING start: $f"
  grep -q "DORA job finish" "$f" || echo "MISSING finish: $f"
done

# Check finish timestamps have if: always()
grep -A1 "DORA job finish" .github/workflows/*.yml | grep "if: always()"
```
