---
name: cluster-drift-injection
description: "Change replicas, environment variables or configmaps directly in the cluster, outside GitOps, to test drift detection and correction"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- changing replicas, environment variables or configmaps directly in the cluster
- testing that OBS or the controller detects and corrects cluster drift
when_not_to_use:
- changing the GitOps repo directly (use repo-drift-injection)
- a drift chaos run on both cluster and repo (use gitops-drift-chaos)
- detecting real drift in a running cluster (use cluster-drift)
inputs:
  cluster:
    type: string
    description: the cluster to change, as in "Injection Commands"
outputs:
  report:
    type: json
    description: cluster-drift.json with each drift and whether it was detected and corrected
escalation: If OBS or the controller does not detect or correct a drift without manual intervention, record it in the report and do not report the run as a success
---

# Skill: Cluster Drift Injection

> **Load trigger:** `"load cluster-drift-injection skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Modify cluster state outside GitOps to test drift detection.

## Responsibilities

- Change replicas
- Change environment variables
- Change configmaps

## Inputs

- Cluster

## Outputs

- `cluster-drift.json`

## Injection Commands

```bash
# Change replica count
kubectl scale deployment/my-app --replicas=5 -n fawkes

# Change environment variable
kubectl set env deployment/my-app NEW_VAR=drifted -n fawkes

# Change configmap
kubectl create configmap my-config --from-literal=key=drifted -n fawkes --dry-run=client -o yaml | kubectl apply -f -
```

## Validation Rules

- [ ] Drift injected successfully
- [ ] Drift detected by OBS or controller
- [ ] Drift corrected automatically
- [ ] No manual intervention required

## Process

1. Inject drift with the "Injection Commands".
2. Watch OBS or the controller detect and correct it, then tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "cluster-drift-injection",
  "status": "success",
  "drifts": [
    {
      "type": "replica_count",
      "injected": 5,
      "detected": true,
      "corrected": true,
      "time_s": 120
    },
    {
      "type": "env_var",
      "injected": "drifted",
      "detected": true,
      "corrected": true,
      "time_s": 150
    }
  ]
}
```

## Success Criteria

- Drift detected by OBS or controller
- Drift corrected automatically
