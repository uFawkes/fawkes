---
name: gitops-drift-chaos
description: "Inject drift into the cluster or GitOps repo, outside GitOps and OBS, to validate drift detection and reconciliation"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- modifying cluster resources outside GitOps to test drift detection
- modifying GitOps manifests without OBS
- validating reconciliation behavior after drift
when_not_to_use:
- only drift in the GitOps repo (use repo-drift-injection)
- only drift in the cluster (use cluster-drift-injection)
- detecting real drift in a running platform (use drift-detection)
inputs:
  gitops_repo:
    type: string
    description: the GitOps repo to drift
  cluster:
    type: string
    description: the cluster to drift
outputs:
  report:
    type: json
    description: drift-chaos.json with detection and correction times
  diff:
    type: text
    description: drift-diff.txt
escalation: If drift is not detected within 60s, not corrected within 300s, or needs manual intervention, record it in the report and do not report the run as a success
---

# Skill: GitOps Drift Chaos

> **Load trigger:** `"load gitops-drift-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Introduce drift into the cluster or GitOps repo to validate detection and correction.

## Responsibilities

- Modify cluster resources outside GitOps
- Modify GitOps manifests without OBS
- Validate drift detection
- Validate reconciliation behavior

## Inputs

- GitOps repo
- Cluster

## Outputs

- `drift-chaos.json`
- `drift-diff.txt`

## Sub-Skills

| Skill                              | Purpose                       |
| ---------------------------------- | ----------------------------- |
| `gitops-drift-chaos/cluster-drift` | Modify cluster state directly |
| `gitops-drift-chaos/repo-drift-injection` | Modify GitOps repo directly |

## Drift Types

| Type             | Injection Method           | Expected Detection | Expected Correction  |
| ---------------- | -------------------------- | ------------------ | -------------------- |
| Replica count    | `kubectl scale`            | OBS detect         | Reconcile to desired |
| Environment vars | `kubectl set env`          | OBS detect         | Reconcile to desired |
| ConfigMap        | `kubectl create configmap` | OBS detect         | Reconcile to desired |
| Image tag        | `git commit`               | Controller detect  | Sync to desired      |
| Manifest content | `git commit`               | Controller detect  | Sync to desired      |

## Validation Rules

- [ ] Drift detected within 60s
- [ ] Drift corrected within 300s
- [ ] No manual intervention required
- [ ] State consistent after correction

## Process

1. Inject the drifts in "Drift Types" with the sub-skills in "Sub-Skills".
2. Time detection and correction, then tick "Validation Rules".
3. Report in the "Output Format", with the diff in drift-diff.txt.

## Output Format

```json
{
  "skill": "gitops-drift-chaos",
  "status": "success",
  "drifts_injected": 5,
  "detection": {
    "cluster_drift": { "detected": true, "time_s": 30 },
    "repo_drift": { "detected": true, "time_s": 45 }
  },
  "correction": {
    "cluster": { "corrected": true, "time_s": 120 },
    "repo": { "corrected": true, "time_s": 180 }
  }
}
```

## Success Criteria

- Drift detected
- Drift corrected
