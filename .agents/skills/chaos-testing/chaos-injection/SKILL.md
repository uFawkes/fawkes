---
name: chaos-injection
description: "Inject controlled failures into PIPE, OBS, GitOps repos, registries and Kubernetes to validate that the system recovers"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- injecting network latency, packet loss or partitions
- killing PIPE or OBS processes mid-operation
- introducing registry outages or GitOps repo conflicts
when_not_to_use:
- only network faults (use network-chaos)
- only process kills (use process-chaos)
- killing pods or failing nodes (use cluster-chaos)
inputs:
  scenarios:
    type: list[string]
    description: chaos scenarios to run, from "Chaos Targets"
  system:
    type: string
    description: the live system to inject into
outputs:
  report:
    type: json
    description: chaos-injection-report.json with recovery, data integrity and GitOps drift
  recovery_metrics:
    type: json
    description: recovery-metrics.json
escalation: If the system does not recover within SLA, or data corruption, GitOps drift or a cascading failure appears, record it in the report and do not report the run as a success
---

# Skill: Chaos Injection

> **Load trigger:** `"load chaos-injection skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Inject controlled failures into PIPE, OBS, GitOps repos, registries, and Kubernetes to validate resilience.

## Responsibilities

- Inject network latency, packet loss, and partitions
- Kill PIPE or OBS processes mid-operation
- Introduce registry outages
- Introduce GitOps repo conflicts

## Inputs

- Chaos scenarios
- Live system

## Outputs

- `chaos-injection-report.json`
- `recovery-metrics.json`

## Sub-Skills

| Skill                     | Purpose                        |
| ------------------------- | ------------------------------ |
| `chaos-injection/network-chaos` | Network fault injection |
| `chaos-injection/process-chaos` | Process kill/restart injection |

## Chaos Targets

| Target        | Fault Type         | Impact             |
| ------------- | ------------------ | ------------------ |
| PIPE build    | Process kill       | Build interruption |
| OBS reconcile | Network partition  | Reconcile delay    |
| Registry      | Connection timeout | Image pull failure |
| GitOps repo   | Lock/unavailable   | Commit failure     |
| K8s API       | Latency            | Controller delay   |

## Validation Rules

- [ ] System recovers gracefully
- [ ] No data corruption
- [ ] No GitOps drift
- [ ] Recovery within SLA
- [ ] No cascading failures

## Tools

- Toxiproxy
- Pumba
- Chaos Mesh

## Process

1. Pick targets from "Chaos Targets" and inject with the sub-skills in "Sub-Skills" and the "Tools".
2. Measure recovery and tick "Validation Rules".
3. Report in the "Output Format", with recovery times in recovery-metrics.json.

## Output Format

```json
{
  "skill": "chaos-injection",
  "status": "success",
  "scenarios_executed": 5,
  "recovery": {
    "pipe": { "recovered": true, "recovery_time_s": 30 },
    "obs": { "recovered": true, "recovery_time_s": 45 }
  },
  "data_integrity": "preserved",
  "gitops_drift": "none"
}
```

## Success Criteria

- System recovers gracefully
- No data corruption
- No GitOps drift
