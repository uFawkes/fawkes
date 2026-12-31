---
name: pod-failure-chaos
description: "Kill application, OBS, PIPE or GitOps controller pods to check that controllers restart them and service stays available"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- killing application pods or OBS and PIPE pods
- validating that the controller restarts a killed pod
when_not_to_use:
- failing whole nodes (use node-failure-chaos)
- killing PIPE or OBS processes mid-operation (use process-chaos)
- a full cluster chaos run (use cluster-chaos)
inputs:
  pods:
    type: list[string]
    description: target pods, from "Kill Targets"
outputs:
  report:
    type: json
    description: pod-failure.json with each pod killed, whether it restarted, and availability
escalation: If a killed pod is not restarted, availability drops or data is lost, record it in the report and do not report the run as a success
---

# Skill: Pod Failure Chaos

> **Load trigger:** `"load pod-failure-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Kill pods to validate controller and application recovery.

## Responsibilities

- Kill application pods
- Kill OBS/PIPE pods
- Validate restart behavior

## Inputs

- Target pods

## Outputs

- `pod-failure.json`

## Kill Targets

| Pod               | Kill Method          | Expected Recovery       |
| ----------------- | -------------------- | ----------------------- |
| Application pod   | `kubectl delete pod` | Deployment restarts pod |
| OBS pod           | `kubectl delete pod` | Deployment restarts pod |
| PIPE pod          | `kubectl delete pod` | Deployment restarts pod |
| GitOps controller | `kubectl delete pod` | Deployment restarts pod |

## Chaos Mesh Config

```yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata:
  name: pod-kill
  namespace: fawkes
spec:
  action: pod-kill
  mode: one
  selector:
    namespaces: [fawkes]
    labelSelectors:
      app: my-app
```

## Validation Rules

- [ ] Pod killed successfully
- [ ] Pod restarted by controller
- [ ] Service availability maintained
- [ ] No data loss

## Process

1. Kill the pods in "Kill Targets" with `kubectl delete pod` or the "Chaos Mesh Config".
2. Watch the controller restart them and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "pod-failure-chaos",
  "status": "success",
  "pods_killed": 3,
  "recovery": [
    { "pod": "my-app-abc123", "killed": true, "restarted": true, "time_s": 15 },
    { "pod": "obs-def456", "killed": true, "restarted": true, "time_s": 20 }
  ],
  "availability": "maintained"
}
```

## Success Criteria

- Successful pod recovery
- Service availability maintained
