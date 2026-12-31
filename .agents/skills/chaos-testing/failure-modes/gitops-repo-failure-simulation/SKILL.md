---
name: gitops-repo-failure-simulation
description: "Validate OBS retry and backoff when the GitOps repo is locked, unreachable, out of disk or rejecting expired auth"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- simulating a locked or unreachable GitOps repo
- validating OBS retry and backoff logic against the GitOps repo
when_not_to_use:
- registry outages (use registry-failure-simulation)
- the full set of failure scenarios (use failure-modes)
- changing the repo outside OBS to test drift (use repo-drift-injection)
inputs:
  gitops_repo:
    type: string
    description: the GitOps repo to make unavailable
outputs:
  report:
    type: json
    description: gitops-repo-failure.json with retry, backoff and graceful-fail results per mode
escalation: If OBS leaves a partial commit, a corrupted repo or inconsistent state after recovery, record it in the report and do not report the run as a success
---

# Skill: GitOps Repo Failure Simulation

> **Load trigger:** `"load gitops-repo-failure-simulation skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Validate OBS behavior when GitOps repo is unavailable or locked.

## Responsibilities

- Simulate repo lock
- Simulate unreachable repo
- Validate retry and backoff logic

## Inputs

- GitOps repo

## Outputs

- `gitops-repo-failure.json`

## Failure Modes

| Mode             | Duration | Expected OBS             |
| ---------------- | -------- | ------------------------ |
| Repo locked      | 60s      | Wait, retry with backoff |
| Repo unreachable | 120s     | Retry, fail gracefully   |
| Auth expired     | 60s      | Fail, alert              |
| Disk full        | 60s      | Fail, alert              |

## Validation Rules

- [ ] OBS retries with backoff
- [ ] No partial commits
- [ ] No corrupted repo
- [ ] Alerts triggered
- [ ] State consistent after recovery

## Process

1. Apply each mode in "Failure Modes" for its duration.
2. Check OBS against the expected behavior and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "gitops-repo-failure-simulation",
  "status": "success",
  "scenarios": [
    { "mode": "repo_locked", "retry": "pass", "backoff": "pass" },
    { "mode": "repo_unreachable", "retry": "pass", "graceful_fail": "pass" }
  ],
  "partial_commits": 0,
  "repo_corruption": 0
}
```

## Success Criteria

- No partial commits
- No corrupted repo
- Correct retry and backoff logic
