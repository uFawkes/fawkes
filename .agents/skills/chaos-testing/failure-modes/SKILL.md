---
name: failure-modes
description: "Validate PIPE and OBS fallback, retry and backoff under registry outages, GitOps repo unavailability and K8s API degradation"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- simulating a registry outage, GitOps repo unavailability or K8s API degradation
- testing fallback, retry and backoff logic in PIPE and OBS
when_not_to_use:
- only a registry outage (use registry-failure-simulation)
- only a locked or unreachable GitOps repo (use gitops-repo-failure-simulation)
- injecting drift into the cluster or GitOps repo (use gitops-drift-chaos)
inputs:
  scenarios:
    type: list[string]
    description: failure scenarios to run, from "Failure Scenarios"
outputs:
  report:
    type: json
    description: failure-mode-report.json with fallback, retry and backoff results per scenario
escalation: If a scenario shows an invalid GitOps update or a cascading failure, record it in the report and do not report the run as a success
---

# Skill: Failure Mode Testing

> **Load trigger:** `"load failure-modes skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Validate PIPE and OBS behavior under predictable failure scenarios.

## Responsibilities

- Simulate registry outages
- Simulate GitOps repo unavailability
- Simulate K8s API degradation
- Validate fallback and retry logic

## Inputs

- Failure scenarios

## Outputs

- `failure-mode-report.json`

## Sub-Skills

| Skill                       | Purpose                        |
| --------------------------- | ------------------------------ |
| `failure-modes/registry-failure-simulation` | Registry failure simulation |
| `failure-modes/gitops-repo-failure-simulation` | GitOps repo failure simulation |

## Failure Scenarios

| Scenario           | Trigger           | Expected Behavior                |
| ------------------ | ----------------- | -------------------------------- |
| Registry down      | Network block     | PIPE retries, fails gracefully   |
| GitOps repo locked | File lock         | OBS waits, retries with backoff  |
| K8s API degraded   | Latency injection | Controller retries, queues work  |
| DNS failure        | DNS block         | Service falls back to cache      |
| Disk full          | Space exhaustion  | Graceful shutdown, no corruption |

## Validation Rules

- [ ] Correct fallback behavior
- [ ] No invalid GitOps updates
- [ ] Retry logic works correctly
- [ ] Backoff implemented
- [ ] No cascading failures

## Process

1. Pick scenarios from "Failure Scenarios"; run the registry and GitOps repo ones with the sub-skills in "Sub-Skills".
2. Check each against its expected behavior and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "failure-modes",
  "status": "success",
  "scenarios": {
    "registry_outage": { "fallback": "pass", "retry": "pass" },
    "gitops_repo_locked": { "fallback": "pass", "backoff": "pass" },
    "k8s_api_degraded": { "fallback": "pass", "queue": "pass" }
  },
  "invalid_gitops_updates": 0,
  "cascading_failures": 0
}
```

## Success Criteria

- Correct fallback behavior
- No invalid GitOps updates
