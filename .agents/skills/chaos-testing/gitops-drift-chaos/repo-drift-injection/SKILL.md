---
name: repo-drift-injection
description: "Change manifests, overlays or image tags directly in the GitOps repo, outside OBS, to test drift detection and correction"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- changing manifests, overlays or image tags directly in the GitOps repo
- testing that the controller detects and corrects repo drift
when_not_to_use:
- changing cluster resources directly (use cluster-drift-injection)
- a drift chaos run on both cluster and repo (use gitops-drift-chaos)
inputs:
  gitops_repo:
    type: string
    description: the GitOps repo to change, as in "Injection Commands"
outputs:
  report:
    type: json
    description: repo-drift.json with each drift and whether it was detected and corrected
escalation: If the controller does not detect or correct a drift without manual intervention, record it in the report and do not report the run as a success
---

# Skill: GitOps Repo Drift Injection

> **Load trigger:** `"load repo-drift-injection skill"` > **DORA:** Cap 5 (Operational Resilience)
> **Token cost:** Low

## Purpose

Modify GitOps repo outside OBS to test drift detection.

## Responsibilities

- Change manifests
- Change overlays
- Change image tags

## Inputs

- GitOps repo

## Outputs

- `repo-drift.json`

## Injection Commands

```bash
# Change image tag
cd gitops-repo
yq -i '.spec.template.spec.containers[0].image = "my-app:drifted"' overlays/dev/deployment.yaml
git add . && git commit -m "drift: inject image tag drift"

# Change replica count
yq -i '.spec.replicas = 5' overlays/dev/deployment.yaml
git add . && git commit -m "drift: inject replica drift"

# Add extra env var
yq -i '.spec.template.spec.containers[0].env += [{"name": "DRIFT", "value": "true"}]' overlays/dev/deployment.yaml
git add . && git commit -m "drift: inject env drift"
```

## Validation Rules

- [ ] Drift injected successfully
- [ ] Drift detected by controller
- [ ] Drift corrected automatically
- [ ] No manual intervention required

## Process

1. Inject drift with the "Injection Commands".
2. Watch the controller detect and correct it, then tick "Validation Rules".
3. Report in the "Output Format".

## Output Format

```json
{
  "skill": "repo-drift-injection",
  "status": "success",
  "drifts": [
    {
      "type": "image_tag",
      "injected": "drifted",
      "detected": true,
      "corrected": true
    },
    {
      "type": "replica_count",
      "injected": 5,
      "detected": true,
      "corrected": true
    },
    {
      "type": "env_var",
      "injected": "DRIFT=true",
      "detected": true,
      "corrected": true
    }
  ]
}
```

## Success Criteria

- Drift detected by controller
- Drift corrected automatically
