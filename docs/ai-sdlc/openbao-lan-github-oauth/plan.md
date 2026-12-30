# Plan: keep the GitHub OAuth secrets off k3s-lan (#3699)

On k3s-lan, the ExternalSecrets `fawkes/backstage-github-oauth` and `monitoring/grafana-github-oauth` fail with
`SecretSyncedError`, because that cluster's OpenBao has no GitHub OAuth apps. They keep the `openbao-secrets`
Application Degraded there. `argocd/argocd-github-oauth` stays on both clusters: the LAN Dex needs it (#3902).

## Owner decisions

- 26 Dec 2026: don't apply the GitHub OAuth secrets on k3s-lan (#3699, option 2).
- 29 Dec 2026, Slack: keep only the Backstage and Grafana ones off (question 2, option 1); Backstage's references
  to its secret are `optional: true`, so leaving it unmet on k3s-lan is fine (question 3, option 1); label AKS's
  in-cluster entry in `infra/azure-argocd/values-aks.yaml` (question 4, option 1).

## Design

Both clusters run the same bootstrap, so nothing under `platform/` can tell them apart. AKS's Argo CD values give
its own cluster entry the label `fawkes.io/github-oauth: "true"`; k3s-lan's has none. An ApplicationSet in
`platform/apps/openbao-secrets` with a cluster generator on that label syncs the two ExternalSecrets, moved to
`platform/apps/openbao-secrets/github-oauth/`, to AKS only.

## Steps

Two PRs, under the file limit. Merge them in this order.

| # | Step | Gate |
|---|------|------|
| 1 | Label AKS's in-cluster entry (`configs.clusterCredentials.in-cluster` in `values-aks.yaml`). Nothing selects it yet. | `tests/unit/test_azure_argocd_root.py`; the owner applies the Terraform root, and the plan shows only the new cluster Secret |
| 2 | Move the two ExternalSecrets to `github-oauth/` and add the ApplicationSet. Merge only after step 1 is applied, or AKS loses them too. | `tests/unit/test_openbao_secrets.py`; after the merge, AKS has both Secrets and k3s-lan's `openbao-secrets` is Healthy |

## Risks

- **A short gap on AKS.** Step 2 moves each ExternalSecret from one Application to another. Argo CD prunes it from
  `openbao-secrets`, and its Secret goes with it, until `openbao-github-oauth` syncs it again. Pods already running
  keep their environment; Backstage's references are optional.
- **The in-cluster Secret.** Argo CD then reads the in-cluster entry from this Secret instead of its built-in one. The
  server URL is the same, so every Application still finds its destination.

## Verification Strategy

- Step 1: the new test fails first and passes after. `helm template` of the argo-cd chart 10.20.9 with
  `values-aks.yaml` renders one Secret, `argocd-cluster-in-cluster`, labelled `argocd.argoproj.io/secret-type: cluster`
  and `fawkes.io/github-oauth: "true"`, with server `https://kubernetes.default.svc`.
- Step 2: `tests/unit/test_openbao_secrets.py` failed first (4 failed, 24 passed) and passes after. `kubectl kustomize platform/apps/openbao-secrets` renders the ApplicationSet and no longer the two moved ExternalSecrets. On AKS after the merge: `kubectl get externalsecret -n fawkes
  backstage-github-oauth` and `-n monitoring grafana-github-oauth` are `SecretSynced`. On k3s-lan: neither exists, and
  the `openbao-secrets` Application is Healthy.
