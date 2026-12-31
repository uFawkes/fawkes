# Plan: the canary error-rate check reads canary pods only (#3936)

**Issue:** #3936 | **Related:** #3556, #3204

## Problem

The `error-rate` analysis selects `service="<name>"`. That label comes from the main Service, which covers stable
and canary pods, so a faulty canary's 5xx rate is averaged with the stable pods' traffic and can pass.

## Change

- The Rollout passes `canary-hash` (`valueFrom: podTemplateHashValue: Latest`) to the analysis.
- Both halves of the query add `pod=~"<name>-<canary-hash>-.+"`. Argo Rollouts names a canary pod
  `<rollout>-<pod template hash>-<suffix>`, and the ServiceMonitor's targets carry the `pod` label.
- The new argument goes after `namespace`, so the overlays' patch of `args/1` still sets the namespace.

## Tasks

| # | Task | Files | Status |
|---|---|---|---|
| 1 | Python template: Rollout argument, query, test | `templates/python-service/gitops-skeleton/base/{deployment,analysis}.yaml`, `tests/unit/test_canary_measures_canary_pods.py` | This PR |
| 2 | Java and Node.js templates, the same change | `templates/{java,nodejs}-service/gitops-skeleton/base/{deployment,analysis}.yaml`, the test | Next PR (5 files) |
| 3 | The live services' gitops repos (`uFawkes/<service>-gitops`) and `beta-check`, the same change | One PR per repo | Needs access to those repos |
| 4 | Prove it: a staging canary that returns 5xx only from the new version fails, and each golden-path service shows measured values, not Inconclusive | Cluster | Not started |

`platform/apps/python-fawkes-path/python-fawkes-path-analysis-template.yaml` (namespace `fawkes`) is left alone: the
live service runs its analysis from its gitops repo.

## Verification Strategy

- `tests/unit/test_canary_measures_canary_pods.py` fills in the Rollout's arguments and checks that both halves of
  the query select the canary hash, and that a stable pod's name doesn't match. Both tests failed before the change.
- The existing template tests (`kubectl kustomize` renders of the overlays included) still pass.
- Not verified: that the series on the cluster carry `pod` with the Rollout's names. Task 4 checks it live.
