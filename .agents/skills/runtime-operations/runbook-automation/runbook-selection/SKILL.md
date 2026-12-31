---
name: runbook-selection
description: "Select the runbook for a classified incident, check that it applies and is auto-executable, and assign a confidence level"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- matching an incident type to a runbook
- validating that a runbook applies before it runs
when_not_to_use:
- running the selected runbook (use runbook-execution)
- classifying the incident in the first place (use incident-triage)
inputs:
  triage_report:
    type: path
    description: triage-report.json
  runbook_index:
    type: string
    description: the runbook library index
outputs:
  selection:
    type: json
    description: selected-runbook.json with the runbook, confidence, auto-executable flag and prerequisites
escalation: Escalate to a human when confidence is LOW, as "Confidence Levels" says
---

# Skill: Runbook Selection

> **Load trigger:** `"load runbook-selection skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Select the correct runbook based on incident classification.

## Responsibilities

- Match incident type to runbook
- Validate runbook applicability
- Provide runbook metadata

## Inputs

- `triage-report.json`
- Runbook library index

## Outputs

- `selected-runbook.json`

## Selection Rules

### Incident Type → Runbook Mapping

| Incident Type        | Runbook             | Priority |
| -------------------- | ------------------- | -------- |
| Pod CrashLoopBackOff | restart-pod         | HIGH     |
| OOMKilled            | increase-memory     | HIGH     |
| Deployment unhealthy | rollback-deployment | HIGH     |
| Node not ready       | cordon-node         | MEDIUM   |
| Disk pressure        | cleanup-disk        | MEDIUM   |
| Service unreachable  | check-network       | LOW      |

### Applicability Validation

- [ ] Runbook exists for incident type
- [ ] Runbook is marked auto-executable
- [ ] Runbook prerequisites met
- [ ] No conflicting runbooks selected

### Confidence Levels

| Level  | Meaning                            | Action                  |
| ------ | ---------------------------------- | ----------------------- |
| HIGH   | Exact match to known incident type | Execute                 |
| MEDIUM | Likely match, some uncertainty     | Execute with validation |
| LOW    | Uncertain match                    | Escalate to human       |

## Process

1. Map the incident type with "Incident Type → Runbook Mapping".
2. Check every item in "Applicability Validation" and assign a level from "Confidence Levels".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "runbook-selection",
  "incident_type": "Pod CrashLoopBackOff",
  "selected_runbook": "restart-pod",
  "confidence": "HIGH",
  "auto_executable": true,
  "prerequisites_met": true,
  "estimated_duration": "30s"
}
```

## Success Criteria

- Correct runbook selected
- Applicability validated
- Confidence level assigned
