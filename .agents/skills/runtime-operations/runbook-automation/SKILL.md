---
name: runbook-automation
description: "Run an operational runbook for an incident type by selecting it, executing its steps in order and validating the results"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- running the runbook for a triaged incident type
- selecting, executing and validating runbook steps
when_not_to_use:
- only choosing the runbook (use runbook-selection)
- only executing a runbook already selected (use runbook-execution)
- an incident with no auto-executable runbook, such as a network partition that needs diagnosis
inputs:
  incident_type:
    type: string
    description: incident type from triage
  runbook_library:
    type: string
    description: the runbook library
outputs:
  report:
    type: json
    description: runbook-execution.json with each step and its result
escalation: Escalate if the runbook fails or after 2 failed steps, and take no destructive action without confirmation
---

# Skill: Runbook Automation

> **Load trigger:** `"load runbook-automation skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Execute operational runbooks automatically based on incident type.

## Responsibilities

- Select correct runbook
- Execute runbook steps
- Validate results
- Escalate if runbook fails

## Inputs

- Incident type (from triage)
- Runbook library

## Outputs

- `runbook-execution.json`

## Sub-Skills

| Skill                          | Purpose                |
| ------------------------------ | ---------------------- |
| `runbook-automation/runbook-selection` | Select correct runbook |
| `runbook-automation/runbook-execution` | Execute runbook steps |

## Runbook Library

| Incident Type        | Runbook             | Auto-Executable      |
| -------------------- | ------------------- | -------------------- |
| Pod CrashLoopBackOff | restart-pod         | Yes                  |
| OOMKilled            | increase-memory     | Yes                  |
| Deployment failure   | rollback-deployment | Yes                  |
| Node not ready       | cordon-node         | Yes                  |
| Disk pressure        | cleanup-disk        | Yes                  |
| Network partition    | check-network       | No (needs diagnosis) |

## Execution Rules

- [ ] Validate runbook applicability before execution
- [ ] Execute steps in order
- [ ] Validate each step before proceeding
- [ ] Stop on failure
- [ ] Log all steps and results

## Safety Rules

- [ ] No destructive actions without confirmation
- [ ] Maximum execution time: 5 minutes
- [ ] Escalate after 2 failed steps

## Process

1. Select the runbook with runbook-selection from "Sub-Skills" and check it in "Runbook Library".
2. Execute it with runbook-execution, following "Execution Rules" and "Safety Rules".
3. Validate the results and log every step to runbook-execution.json.

## Success Criteria

- Correct runbook selected
- Runbook executed safely
- Results validated
