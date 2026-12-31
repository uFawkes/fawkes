---
name: network-chaos
description: "Inject latency, packet loss, bandwidth limits or partitions between PIPE, OBS, the registry and the cluster"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- adding latency, packet loss or bandwidth limits between services
- creating a network partition between PIPE and OBS
when_not_to_use:
- killing or restarting processes (use process-chaos)
- a full chaos run across targets (use chaos-injection)
- a registry outage with retry and fallback checks (use registry-failure-simulation)
inputs:
  targets:
    type: list[string]
    description: target services, as in "Network Fault Types"
outputs:
  report:
    type: json
    description: network-chaos.json with the faults injected and recovery per service
escalation: If a service does not tolerate the degraded network, does not recover in the expected time, or corrupts data, record it in the report and do not report the run as a success
---

# Skill: Network Chaos

> **Load trigger:** `"load network-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Inject network faults between PIPE, OBS, registry, and cluster.

## Responsibilities

- Add latency
- Add packet loss
- Add bandwidth limits
- Create network partitions

## Inputs

- Target services

## Outputs

- `network-chaos.json`

## Network Fault Types

| Fault           | Parameter   | Target           |
| --------------- | ----------- | ---------------- |
| Latency         | duration_ms | PIPE ↔ Registry |
| Packet loss     | percentage  | OBS ↔ GitOps    |
| Bandwidth limit | rate        | All services     |
| Partition       | duration_s  | PIPE ↔ OBS      |

## Toxiproxy Config

```json
{
  "name": "pipe-registry-latency",
  "listen": "0.0.0.0:8474",
  "upstream": "registry:5000",
  "toxics": [
    {
      "type": "latency",
      "attributes": { "latency": 5000 }
    }
  ]
}
```

## Validation Rules

- [ ] Network faults injected successfully
- [ ] Services tolerate degraded network
- [ ] Recovery within expected time
- [ ] No data corruption

## Process

1. Pick faults from "Network Fault Types" and inject them with the "Toxiproxy Config".
2. Watch the services tolerate and recover, then tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "network-chaos",
  "status": "success",
  "faults_injected": [
    { "type": "latency", "target": "pipe-registry", "value": "5000ms" },
    { "type": "packet_loss", "target": "obs-gitops", "value": "10%" }
  ],
  "recovery": {
    "pipe": { "recovered": true, "time_s": 30 },
    "obs": { "recovered": true, "time_s": 45 }
  }
}
```

## Success Criteria

- System tolerates degraded network
- Recovery within SLA
