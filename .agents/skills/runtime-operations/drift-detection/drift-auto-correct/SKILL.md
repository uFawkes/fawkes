---
name: drift-auto-correct
description: "Correct drift by reconciling cluster state with GitOps state, validating the result and rolling back if the correction fails"
license: MIT
compatibility: Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Gemini CLI
metadata:
  author: paruff
  suite: uFawkesAI
when_to_use:
- triggering GitOps reconciliation for detected drift
- validating a drift correction
- rolling back when a correction fails
when_not_to_use:
- finding drift in the first place (use drift-detection)
- a SEV1 incident, an RBAC change or a secret value, which "Safety Rules" bars from auto-correction
- injecting drift for a chaos test (use gitops-drift-chaos)
inputs:
  drift_report:
    type: path
    description: drift-report.json
  gitops_context:
    type: string
    description: the Flux or ArgoCD context to reconcile with
outputs:
  report:
    type: json
    description: drift-correction.json with the action, tool, result, validation and health after correction
escalation: Escalate after 2 failed correction attempts, and never auto-correct a SEV1 incident, an RBAC change or a secret value
---

# Skill: Drift Auto-Correction

> **Load trigger:** `"load drift-auto-correct skill"` > **DORA:** Cap 4 (AI Policy)
> **Token cost:** Low

## Purpose

Automatically correct drift by reconciling cluster state with GitOps state.

## Responsibilities

- Trigger GitOps reconciliation
- Validate correction
- Trigger rollback if correction fails
- Log correction actions

## Inputs

- `drift-report.json`
- GitOps context

## Outputs

- `drift-correction.json`

## Correction Actions

### GitOps Reconciliation

```bash
# Flux
flux reconcile kustomization <name> -n <namespace>

# ArgoCD
argocd app sync <app-name>
```

### Validation

```bash
# Compare after reconciliation
kubectl get <resource> -o yaml | diff - expected.yaml
```

### Rollback (if correction fails)

```bash
# Flux
flux suspend kustomization <name>
kubectl rollout undo deployment/<name> -n <namespace>

# ArgoCD
argocd app rollback <app-name>
```

## Correction Rules

- [ ] Reconciliation triggered within 1 minute of drift detection
- [ ] Correction validated after execution
- [ ] Rollback triggered if correction fails
- [ ] Maximum 2 correction attempts before escalation

## Safety Rules

- [ ] No auto-correction for SEV1 incidents
- [ ] No auto-correction for RBAC changes
- [ ] No auto-correction for secret values
- [ ] Log all correction actions

## Process

1. Check the drift against "Safety Rules"; do not auto-correct what they bar.
2. Reconcile, validate and, if the correction fails, roll back with "Correction Actions", following "Correction Rules".
3. Log every action and report in the "Output Format".

## Output Format

```json
{
  "skill": "drift-auto-correct",
  "drift_resource": "deployment/my-app",
  "correction": {
    "action": "reconcile",
    "tool": "flux",
    "result": "success",
    "validated": true
  },
  "post_correction_health": "healthy",
  "duration_ms": 5000
}
```

## Success Criteria

- Drift corrected safely
- Correction validated
- Actions logged
