---
name: cluster-chaos
description: "Validate Kubernetes resilience under pod failures, node failures, API latency and disk pressure, and check that controllers recover"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- killing pods or nodes to test cluster recovery
- introducing Kubernetes API latency
- validating controller recovery and self-healing
when_not_to_use:
- only killing pods (use pod-failure-chaos)
- only failing nodes (use node-failure-chaos)
- killing PIPE or OBS processes or injecting network faults (use chaos-injection)
inputs:
  cluster:
    type: string
    description: the cluster to run the chaos scenarios against
outputs:
  report:
    type: json
    description: cluster-chaos.json with recovery per scenario, GitOps drift, data loss and availability
  recovery_report:
    type: json
    description: recovery-report.json
escalation: If the cluster does not recover, or GitOps drift, data loss or lost availability appears, record it in the report and do not report the run as a success
---

# Skill: Cluster Chaos & Recovery

> **Load trigger:** `"load cluster-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Validate Kubernetes resilience under node failures, pod failures, and API degradation.

## Responsibilities

- Kill pods
- Kill nodes
- Introduce API latency
- Validate controller recovery

## Inputs

- Cluster

## Outputs

- `cluster-chaos.json`
- `recovery-report.json`

## Sub-Skills

| Skill                        | Purpose                    |
| ---------------------------- | -------------------------- |
| `cluster-chaos/pod-failure-chaos` | Kill pods to test recovery |
| `cluster-chaos/node-failure-chaos` | Simulate node failures |

## Chaos Scenarios

| Scenario      | Tool       | Expected Behavior                |
| ------------- | ---------- | -------------------------------- |
| Pod failure   | Chaos Mesh | Pod restarted, service available |
| Node failure  | Chaos Mesh | Workloads rescheduled            |
| API latency   | Chaos Mesh | Controller retries, queues work  |
| Disk pressure | Chaos Mesh | Eviction, reschedule             |

## Validation Rules

- [ ] Successful recovery
- [ ] No GitOps drift
- [ ] No data loss
- [ ] Service availability maintained
- [ ] Controller self-healing works

## Process

1. Run the scenarios in "Chaos Scenarios", using the sub-skills in "Sub-Skills" for pods and nodes.
2. Check each expected behavior and tick "Validation Rules".
3. Report in the "Output Format", with recovery details in recovery-report.json.

## Output Format

```json
{
  "skill": "cluster-chaos",
  "status": "success",
  "scenarios": {
    "pod_failure": { "recovered": true, "time_s": 30 },
    "node_failure": { "rescheduled": true, "time_s": 120 }
  },
  "gitops_drift": "none",
  "data_loss": "none",
  "availability": "maintained"
}
```

## Success Criteria

- Successful recovery
- No GitOps drift
- Service availability maintained
