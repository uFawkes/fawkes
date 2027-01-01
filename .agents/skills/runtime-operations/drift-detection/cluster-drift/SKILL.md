---
name: cluster-drift
description: "Detect changes made directly to the cluster outside GitOps by comparing live state with the GitOps manifests and classifying each difference by severity"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- comparing live cluster state to the GitOps manifests for an environment
- finding changes made with kubectl or the console instead of through GitOps
- producing a drift diff with a severity for each change
when_not_to_use:
- drift in the Git repository itself, or the whole drift check across repo and cluster (use drift-detection)
- correcting the drift once found (use drift-auto-correct)
- injecting drift for a chaos test (use cluster-drift-injection)
inputs:
  cluster_state:
    type: string
    description: live resources from kubectl get -o yaml for the namespaces in scope
  gitops_manifests:
    type: path
    description: the GitOps overlay for the environment, rendered with kustomize build
outputs:
  report:
    type: json
    description: cluster-drift.json with each drifted resource, its expected and actual values and its severity
escalation: Report HIGH drift from "Drift Classification" in cluster-drift.json and leave correction to drift-auto-correct; never read or print secret values, only key names
---

# Skill: Cluster Drift Detection

> **Load trigger:** `"load cluster-drift skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Detect changes made directly to the cluster outside GitOps.

## Responsibilities

- Compare live cluster state to GitOps manifests
- Detect unauthorized changes
- Produce drift diff
- Classify drift severity

## Inputs

- Cluster state (from kubectl)
- GitOps manifests

## Outputs

- `cluster-drift.json`

## Comparison Scope

| Resource Type   | Comparison                      |
| --------------- | ------------------------------- |
| Deployments     | Image, replicas, env, resources |
| Services        | Ports, selector, type           |
| ConfigMaps      | Data content                    |
| Secrets         | Key names (not values)          |
| Ingresses       | Rules, TLS config               |
| NetworkPolicies | Rules                           |

## Drift Classification

| Drift                   | Severity | Example                 |
| ----------------------- | -------- | ----------------------- |
| Image tag changed       | HIGH     | Manual image update     |
| Replicas changed        | MEDIUM   | Manual scale            |
| Config changed          | HIGH     | ConfigMap edited        |
| Secret added            | HIGH     | Secret created manually |
| Resource limits changed | MEDIUM   | Resource edited         |

## Process

1. Get the live state of each resource type in "Comparison Scope": `kubectl get <resource> -o yaml`.
2. Diff it against the GitOps state: `kustomize build overlays/<env> | kubectl diff -f -`.
3. Classify each difference with "Drift Classification".
4. Report in the "Output Format".

## Output Format

```json
{
  "skill": "cluster-drift",
  "drift_detected": true,
  "drift": [
    {
      "resource": "deployment/my-app",
      "namespace": "production",
      "type": "image_changed",
      "expected": "my-app:v1.2.3",
      "actual": "my-app:v1.2.4",
      "severity": "HIGH",
      "detected_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

## Success Criteria

- Accurate cluster drift detection
- All resource types compared
- Drift severity classified
