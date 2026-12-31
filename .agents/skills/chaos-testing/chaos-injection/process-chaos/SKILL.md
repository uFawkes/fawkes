---
name: process-chaos
description: "Kill or restart PIPE, OBS or the GitOps controller during critical operations to validate recovery"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- killing PIPE during a build or image push
- killing OBS during a reconcile or GitOps commit
- validating recovery after a process is terminated
when_not_to_use:
- network faults (use network-chaos)
- killing Kubernetes pods (use pod-failure-chaos)
- a full chaos run across targets (use chaos-injection)
inputs:
  process:
    type: string
    description: target process, from "Kill Scenarios"
outputs:
  report:
    type: json
    description: process-chaos.json with each kill, its recovery time, state integrity and partial writes
escalation: If a kill leaves corrupted state, a partial GitOps write or inconsistent state, or recovery misses SLA, record it in the report and do not report the run as a success
---

# Skill: Process Chaos

> **Load trigger:** `"load process-chaos skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Kill or restart PIPE or OBS processes during critical operations.

## Responsibilities

- Kill PIPE during build
- Kill OBS during GitOps update
- Validate recovery behavior

## Inputs

- Target process

## Outputs

- `process-chaos.json`

## Kill Scenarios

| Process           | Kill Point    | Expected Behavior                        |
| ----------------- | ------------- | ---------------------------------------- |
| PIPE              | Mid-build     | Build marked failed, no partial artifact |
| PIPE              | Image push    | Push retried, no orphan image            |
| OBS               | Mid-reconcile | Reconcile retried, no partial write      |
| OBS               | Git commit    | Commit rolled back, no partial commit    |
| GitOps controller | Sync          | Sync retried, no drift                   |

## Pumba Command

```bash
# Kill PIPE process
pumba kill --name "pipe-kill" pipe

# Kill OBS process
pumba kill --name "obs-kill" obs
```

## Validation Rules

- [ ] Process killed successfully
- [ ] No corrupted state
- [ ] No partial GitOps writes
- [ ] Recovery within SLA
- [ ] State consistent after recovery

## Process

1. Pick a kill point from "Kill Scenarios" and kill the process with the "Pumba Command".
2. Check the expected behavior and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "process-chaos",
  "status": "success",
  "kills": [
    {
      "process": "pipe",
      "during": "build",
      "recovered": true,
      "recovery_time_s": 30
    },
    {
      "process": "obs",
      "during": "reconcile",
      "recovered": true,
      "recovery_time_s": 45
    }
  ],
  "state_integrity": "preserved",
  "partial_writes": 0
}
```

## Success Criteria

- No corrupted state
- No partial GitOps writes
- Recovery within SLA
