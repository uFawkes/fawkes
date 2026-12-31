---
name: registry-failure-simulation
description: "Validate PIPE retry and OBS cached-digest fallback when the registry is down, partly down, slow or failing auth"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- blocking registry access to test PIPE retry logic
- checking that OBS falls back to a cached digest during a registry outage
when_not_to_use:
- GitOps repo outages (use gitops-repo-failure-simulation)
- the full set of failure scenarios (use failure-modes)
- measuring registry performance under load (use registry-load-testing)
inputs:
  registry_endpoint:
    type: string
    description: the registry endpoint to block, as in "Toxiproxy Config"
outputs:
  report:
    type: json
    description: registry-failure.json with PIPE and OBS results per mode
escalation: If an invalid image reference appears or PIPE does not fail gracefully after max retries, record it in the report and do not report the run as a success
---

# Skill: Registry Failure Simulation

> **Load trigger:** `"load registry-failure-simulation skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Validate PIPE and OBS behavior when the registry is unavailable.

## Responsibilities

- Block registry access
- Validate PIPE retry logic
- Validate OBS digest resolution fallback

## Inputs

- Registry endpoint

## Outputs

- `registry-failure.json`

## Failure Modes

| Mode            | Duration | Expected PIPE  | Expected OBS      |
| --------------- | -------- | -------------- | ----------------- |
| Complete outage | 60s      | Retry, fail    | Use cached digest |
| Partial outage  | 30s      | Retry, succeed | Retry, succeed    |
| Slow response   | 120s     | Timeout, retry | Timeout, retry    |
| Auth failure    | 60s      | Fail, alert    | Fail, alert       |

## Toxiproxy Config

```json
{
  "name": "registry-outage",
  "listen": "0.0.0.0:5000",
  "upstream": "registry:5000",
  "enabled": true
}
```

## Validation Rules

- [ ] PIPE retries correctly
- [ ] PIPE fails gracefully after max retries
- [ ] OBS falls back to cached digest
- [ ] No invalid image references
- [ ] Alerts triggered

## Process

1. Block the registry with the "Toxiproxy Config" for each mode in "Failure Modes".
2. Check PIPE and OBS against the expected behavior and tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "registry-failure-simulation",
  "status": "success",
  "scenarios": [
    {
      "mode": "complete_outage",
      "pipe": "fail_gracefully",
      "obs": "cached_digest"
    },
    {
      "mode": "partial_outage",
      "pipe": "retry_succeed",
      "obs": "retry_succeed"
    }
  ],
  "invalid_image_references": 0
}
```

## Success Criteria

- No invalid image references
- Correct retry and fallback behavior
