---
name: cross-cluster-detection
description: "Detect incidents that span clusters by comparing error rates, latency and pod health, and classify them as multi-cluster, regional or global"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- comparing metrics across clusters
- detecting correlated failures or a regional outage
when_not_to_use:
- remediating an incident across clusters (use cluster-coordination)
- correlating signals within one cluster (use incident-correlation)
inputs:
  cluster_metrics:
    type: list[string]
    description: metrics for each cluster
outputs:
  incident:
    type: json
    description: cross-cluster-incident.json with the incident type, affected clusters, evidence and severity
escalation: Report each match with its severity from "Correlated Failures" and its evidence; remediation is left to cluster-coordination, which takes cross-cluster-incident.json as input
---

# Skill: Cross-Cluster Incident Detection

> **Load trigger:** `"load cross-cluster-detection skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Detect incidents that span multiple clusters.

## Responsibilities

- Compare cluster metrics
- Detect correlated failures
- Identify regional outages

## Inputs

- Cluster metrics (per cluster)

## Outputs

- `cross-cluster-incident.json`

## Detection Rules

### Correlated Failures

| Pattern                              | Classification         | Severity |
| ------------------------------------ | ---------------------- | -------- |
| Same service failing in 2+ clusters  | Multi-cluster incident | HIGH     |
| All services failing in 1 cluster    | Cluster outage         | CRITICAL |
| All clusters affected simultaneously | Global incident        | CRITICAL |
| Same symptom in same region          | Regional outage        | HIGH     |

### Detection Methods

- [ ] Compare error rates across clusters
- [ ] Compare latency across clusters
- [ ] Compare pod health across clusters
- [ ] Detect simultaneous failures

## Process

1. Compare the clusters with the checks in "Detection Methods".
2. Classify any match with "Correlated Failures".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "cross-cluster-detection",
  "incident_detected": true,
  "incident_type": "multi-cluster",
  "affected_clusters": ["us-east-1", "eu-west-1"],
  "symptom": "payment-api high error rate",
  "evidence": [
    { "cluster": "us-east-1", "error_rate": 0.15 },
    { "cluster": "eu-west-1", "error_rate": 0.12 }
  ],
  "severity": "HIGH"
}
```

## Success Criteria

- Accurate cross-cluster detection
- Incident type classified
- Affected clusters identified
