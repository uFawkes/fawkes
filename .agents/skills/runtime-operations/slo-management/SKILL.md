---
name: slo-management
description: "Monitor and enforce SLOs by tracking error budget burn rate, detecting violations and triggering rollback or remediation"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- tracking error budget burn rate against SLO definitions
- detecting SLO violations and triggering the response
- producing an SLO report
when_not_to_use:
- only computing burn rate and budget remaining (use error-budget)
- only responding to a violation already detected (use slo-violation-response)
- writing Prometheus burn-rate alert rules (use slo-burn-rate-alert)
inputs:
  slo_definitions:
    type: list[string]
    description: SLO definitions with target and window, as in "SLO Definitions"
  metrics:
    type: string
    description: latency, availability and error rate metrics
outputs:
  report:
    type: json
    description: slo-report.json with each SLO's status and burn rates
  error_budget:
    type: json
    description: error-budget.json
escalation: Act on the burn rate as "Burn Rate Thresholds" says (over 14.4x is CRITICAL and means immediate rollback), through slo-violation-response and its Safety Rules
---

# Skill: SLO Management

> **Load trigger:** `"load slo-management skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Define, monitor, and enforce service-level objectives (SLOs).

## Responsibilities

- Track error budget burn rate
- Detect SLO violations
- Trigger rollback or remediation
- Produce SLO reports

## Inputs

- SLO definitions
- Metrics (latency, availability, error rate)

## Outputs

- `slo-report.json`
- `error-budget.json`

## Sub-Skills

| Skill                               | Purpose                      |
| ----------------------------------- | ---------------------------- |
| `slo-management/error-budget`       | Track error budget burn rate |
| `slo-management/slo-violation-response` | Respond to SLO violations |

## SLO Definitions

| SLO           | Target  | Window  |
| ------------- | ------- | ------- |
| Availability  | 99.9%   | 30 days |
| Latency (p99) | < 500ms | 30 days |
| Error rate    | < 0.1%  | 30 days |

## Burn Rate Thresholds

| Burn Rate | Severity | Action                   |
| --------- | -------- | ------------------------ |
| > 14.4x   | CRITICAL | Immediate rollback       |
| > 6x      | HIGH     | Alert + prepare rollback |
| > 3x      | MEDIUM   | Alert + investigate      |
| > 1x      | LOW      | Monitor                  |

## Process

1. Track burn rate and budget remaining with error-budget from "Sub-Skills".
2. Grade the burn rate with "Burn Rate Thresholds" and respond with slo-violation-response.
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "slo-management",
  "slos": [
    {
      "name": "availability",
      "target": 99.9,
      "current": 99.95,
      "status": "healthy",
      "error_budget_remaining_percent": 50
    }
  ],
  "burn_rates": {
    "1h": 2.5,
    "6h": 1.8,
    "24h": 1.2
  }
}
```

## Success Criteria

- Accurate SLO tracking
- Burn rate calculated correctly
- Violations trigger appropriate response
