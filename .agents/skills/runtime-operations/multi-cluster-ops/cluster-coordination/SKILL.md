---
name: cluster-coordination
description: "Coordinate remediation across clusters sequentially, in parallel or canary-first, validating each cluster and aggregating the results"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- triggering remediation per cluster for a cross-cluster incident
- validating each cluster's health after remediation
- aggregating per-cluster remediation results
when_not_to_use:
- deciding whether an incident spans clusters (use cross-cluster-detection)
- remediating within a single cluster (use auto-remediation)
inputs:
  incident:
    type: path
    description: cross-cluster-incident.json
  cluster_contexts:
    type: list[string]
    description: the kube contexts of the affected clusters
outputs:
  report:
    type: json
    description: cluster-coordination.json with each cluster's remediation, result and health after, and the overall result
escalation: Escalate if any cluster fails, as "Execution Rules" requires
---

# Skill: Cluster Coordination Engine

> **Load trigger:** `"load cluster-coordination skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Coordinate remediation across multiple clusters.

## Responsibilities

- Trigger remediation per cluster
- Validate cluster-specific health
- Aggregate results

## Inputs

- `cross-cluster-incident.json`
- Cluster contexts

## Outputs

- `cluster-coordination.json`

## Coordination Strategies

| Strategy   | Description                            | Use When                  |
| ---------- | -------------------------------------- | ------------------------- |
| Sequential | Fix one cluster at a time              | Low risk, verify approach |
| Parallel   | Fix all clusters simultaneously        | High urgency, known fix   |
| Canary     | Fix one cluster, validate, then others | Uncertain fix             |

## Execution Rules

- [ ] Execute per-cluster remediation
- [ ] Validate each cluster after remediation
- [ ] Aggregate results
- [ ] Escalate if any cluster fails

## Process

1. Pick a strategy from "Coordination Strategies".
2. Run per-cluster remediation, validate each cluster and aggregate the results, as "Execution Rules" lists.
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "cluster-coordination",
  "strategy": "parallel",
  "clusters": [
    {
      "name": "us-east-1",
      "remediation": "rollback-deployment",
      "result": "success",
      "health_after": "healthy"
    },
    {
      "name": "eu-west-1",
      "remediation": "rollback-deployment",
      "result": "success",
      "health_after": "healthy"
    }
  ],
  "overall_result": "success",
  "total_duration_ms": 30000
}
```

## Success Criteria

- Coordinated multi-cluster remediation
- All clusters validated
- Results aggregated
