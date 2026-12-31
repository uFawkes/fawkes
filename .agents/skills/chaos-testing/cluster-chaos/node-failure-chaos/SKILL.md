---
name: node-failure-chaos
description: "Drain, cordon or delete cluster nodes to check that workloads reschedule with no data loss and availability is kept"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- draining, cordoning or deleting nodes
- validating workload rescheduling and PVC migration after a node failure
when_not_to_use:
- killing single pods (use pod-failure-chaos)
- a full cluster chaos run (use cluster-chaos)
inputs:
  nodes:
    type: list[string]
    description: cluster nodes to fail, as in "Chaos Mesh Config"
outputs:
  report:
    type: json
    description: node-failure.json with the node, method, pods evicted and rescheduled, and availability
escalation: If workloads do not reschedule, availability drops, data is lost or a PVC fails to migrate, record it in the report and do not report the run as a success
---

# Skill: Node Failure Chaos

> **Load trigger:** `"load node-failure-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Simulate node failures to validate cluster resilience.

## Responsibilities

- Drain nodes
- Delete nodes
- Validate workload rescheduling

## Inputs

- Cluster nodes

## Outputs

- `node-failure.json`

## Node Failure Methods

| Method     | Tool                  | Impact                         |
| ---------- | --------------------- | ------------------------------ |
| Drain      | `kubectl drain`       | Pods evicted, rescheduled      |
| Delete     | `kubectl delete node` | Node removed, pods rescheduled |
| Cordon     | `kubectl cordon`      | No new pods scheduled          |
| Chaos Mesh | NodeChaos             | Automated node failure         |

## Chaos Mesh Config

```yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: NodeChaos
metadata:
  name: node-failure
spec:
  action: node-failure
  mode: one
  selector:
    labelSelectors:
      "node-role": "worker"
```

## Validation Rules

- [ ] Node failure simulated
- [ ] Workloads rescheduled
- [ ] Service availability maintained
- [ ] No data loss
- [ ] PVC migration successful

## Process

1. Pick a method from "Node Failure Methods", or apply the "Chaos Mesh Config".
2. Watch workloads reschedule and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "node-failure-chaos",
  "status": "success",
  "node": "worker-2",
  "method": "drain",
  "pods_evicted": 5,
  "pods_rescheduled": 5,
  "reschedule_time_s": 60,
  "availability": "maintained",
  "data_loss": "none"
}
```

## Success Criteria

- Successful rescheduling
- Service availability maintained
- No data loss
