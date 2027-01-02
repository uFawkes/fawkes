# A fresh cluster that does not converge

**Audience:** whoever installed Fawkes on a new cluster and has applications that are not `Synced` and `Healthy`.
**Related:** [Install on AKS from a release](adopter-install-aks.md).

Start here. Both commands only read:

```bash
kubectl config current-context   # must be the new cluster
kubectl -n argocd get applications
```

Give a new cluster 20 minutes first. Then find your symptom. Every check is read-only. Fix through Git or by re-running
the install step named. Never `kubectl apply` a change by hand.

## Expected to stay unhealthy

These need a token only a person can supply (`./scripts/put-secret.sh`, see
[secrets management](../how-to/security/secrets-management.md)):

| Application | Waits for |
| --- | --- |
| `openbao-secrets` | the ExternalSecrets for GitHub, Slack, registry, signing and backup values |
| `dora-metrics` | `fawkes/dora-metrics-github-token` |
| `backstage` | `fawkes/ghcr-pull` (its image is private), `backstage-plane-token`, `backstage-scaffolder-token` |

## Symptoms

| Symptom | Check | Fix |
| --- | --- | --- |
| `openbao` stays `Progressing`; many apps report `secret "..." not found` | `kubectl -n openbao get secret openbao-unseal-key` says not found | Run `./scripts/bootstrap-secrets.sh`, then, once `openbao-0` is ready, `./scripts/store-secrets.sh`. Back the key up; never delete it. |
| OpenBao runs, but ExternalSecrets are not `SecretSynced` | `kubectl get externalsecret -A` | Run `./scripts/store-secrets.sh` (it never replaces a value). External Secrets retries on its own. |
| `*-fawkes-path` apps are `Unknown`: "repo is not permitted in project" | `kubectl -n argocd get appproject golden-paths-prod -o jsonpath='{.spec.sourceRepos}'` | The projects do not list your repository owner. Use a release from `v0.3.172` on, or change `sourceRepos` in `platform/bootstrap/project-golden-paths-*.yaml`. |
| `postgresql` or `fawkes-networking` stays `Missing`: a CloudNativePG or cert-manager kind "not found" | `kubectl get crd clusters.postgresql.cnpg.io certificates.cert-manager.io` | The sync used up its 5 retries before the CRDs existed. This was seen in November 2026 and not on a fresh `v0.4.10` cluster, so first check that your release is that one or later. Once the CRDs exist, sync the application from the Argo CD UI: it applies what Git already says. |
| A pod shows `ImagePullBackOff` for `ghcr.io/paruff/*` | `kubectl -n fawkes describe pod <pod>` shows `denied` | The package is private. Put a pull secret in OpenBao (`fawkes/ghcr-pull`, and `staging/` and `prod/` for golden-path apps): see [multi-provider setup](../MULTI_PROVIDER_SETUP.md). |
| Pods stay `Pending`: `Insufficient cpu` or `memory` | `kubectl get events -A --field-selector reason=FailedScheduling` | Raise `max_count` in your `aks/main.tf`, commit, then `terraform plan` and apply that plan. Check your regional vCPU quota first: `az vm list-usage --location <region> -o table`. |
| A `ValidatingWebhookConfiguration` stays `OutOfSync` | `argocd app diff <app>` | `cert-manager`, `tekton` and `kyverno` already ignore or patch the fields the cluster adds. If a new field differs, add it to that application's `ignoreDifferences` in Git. |
| An Application in the `fawkes` namespace is never synced: "not permitted to use project" | `kubectl -n argocd get appproject default -o jsonpath='{.spec.sourceNamespaces}'` prints nothing | The `default` project does not list the namespace. Add `sourceNamespaces: [fawkes]` in `platform/bootstrap/project-default.yaml` through Git ([#2412](https://github.com/paruff/fawkes/issues/2412)). |
| `postgresql` is not Healthy and `db-shared-dev` has no pod | `kubectl -n fawkes get objectstore db-shared-backups` says not found, and `postgresBackups` is `"true"` in `path-based-applications.yaml` | Set `postgresBackups` to `"false"`, or make this cluster's backup store: `./scripts/create-backup-store.sh <storage account> aks`. The operator creates no database pod while it waits for the store ([#3975](https://github.com/uFawkes/fawkes/issues/3975)). |

## Still stuck

Record the application, its `status.conditions` and the warning events on an issue:

```bash
kubectl -n argocd get application <name> -o jsonpath='{.status.conditions}'
kubectl get events -A --field-selector type=Warning --sort-by=.lastTimestamp
```
