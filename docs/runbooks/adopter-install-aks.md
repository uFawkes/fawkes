# Install Fawkes on AKS from a tagged release

**Audience:** an adopter with an Azure subscription and a GitHub account, who has not worked on Fawkes.
**Result:** an AKS cluster running Argo CD, built from one Fawkes release tag, with the platform pinned to that tag.
**Time:** about 90 minutes, most of it waiting for Azure.
**Status:** draft. It is not proven until someone other than its author follows it and records the result at the end (#2353).

A release is the git tag `vX.Y.Z` (ADR-044). Everything below uses one tag. Older releases do not work with these steps.

## Before you start

- An Azure subscription where you can create resource groups and an AKS cluster (Contributor or Owner).
- `az` (signed in with `az login`), `terraform` 1.11 or later, `kubectl`, `git`, `jq`, `openssl` and `htpasswd` (macOS has it; on Debian or Ubuntu it is in `apache2-utils`).
- Quota for 16 to 28 vCPUs of the `Standard_D4ads_v6` size in your region: one system node and 3 to 6 user nodes of 4 vCPUs. Check it with `az vm list-usage --location <region> -o table`.
- A storage account and container for Terraform state. Create them yourself; the roots never create their own state store.
- The public IP address you will run Terraform from, as a `/32`. The API server rejects `0.0.0.0/0`.
- The tag to install. Pick the newest on the releases page of github.com/uFawkes/fawkes and use it everywhere below in place of `v0.4.10`.
- `python3` with `PyYAML==6.0.5` and `check-jsonschema==0.40.0` (`pip install PyYAML==6.0.5 check-jsonschema==0.40.0`).

## 0. Write your deployment's config

Your choices (domain, cloud and region, GitHub organisation, which services run as SaaS) go in one file, `fawkes.config.yaml` (ADR-045). A command asks for them and writes it; it asks for no secret and changes no cluster.

```bash
git clone --depth 1 --branch v0.4.10 https://github.com/paruff/fawkes.git fawkes-src
python3 fawkes-src/scripts/configure.py --output my-infra/fawkes.config.yaml
```

Answer `azure` for the cloud and `github` for the Git host. To repeat it without prompts, put the answers in a file and pass `--answers <file>`. It checks the file before writing it and prints the `put-secret.sh` lines for the secrets you supply in step 5b. Commit `my-infra/fawkes.config.yaml`; the steps below take `deployment.name` and `cloud.region` from it.

**Check:** run the same command again with the same answers; it prints `unchanged`.

## 1. Copy the two Terraform roots

```bash
mkdir -p my-infra/aks my-infra/argocd
cp fawkes-src/infra/terraform/modules/azure/examples/adopter/aks/main.tf.example     my-infra/aks/main.tf
cp fawkes-src/infra/terraform/modules/azure/examples/adopter/argocd/main.tf.example  my-infra/argocd/main.tf
```

If you chose a newer tag, edit every `?ref=` string in each file to that tag. They must match. Also set the `azurerm` `version` in `aks/main.tf` to the one the tag's modules pin (`grep -A1 hashicorp/azurerm fawkes-src/infra/terraform/modules/azure/network/main.tf`), or `terraform init` finds no version that fits both. Commit `my-infra` to your own repository; keep tfvars, state and kubeconfig out of it.

**Check:** `grep -rn 'ref=' my-infra` prints the same tag on every line.

## 2. Build the cluster

```bash
cd my-infra/aks
terraform init \
  -backend-config="resource_group_name=<state resource group>" \
  -backend-config="storage_account_name=<state storage account>" \
  -backend-config="container_name=<state container>" \
  -backend-config="key=aks.tfstate" \
  -backend-config="use_azuread_auth=true"
export TF_VAR_subscription_id="<subscription id>"
terraform plan -out=aks.tfplan \
  -var location=<cloud.region> -var name=<deployment.name> \
  -var 'api_server_authorized_ips=["<your ip>/32"]'
```

Read the plan. It should create one resource group, one virtual network with its AKS subnet, and one AKS cluster with a system pool and a user pool, and destroy nothing. Then apply the saved plan:

```bash
terraform apply aks.tfplan
```

**Check:** `terraform output` shows `resource_group_name` and `cluster_name`.

## 3. Get access to the cluster

```bash
az aks get-credentials --admin -g "$(terraform output -raw resource_group_name)" \
  -n "$(terraform output -raw cluster_name)" --file ../kubeconfig
export KUBECONFIG="$PWD/../kubeconfig"
kubectl get nodes
```

`--admin` is needed because the new cluster checks Azure roles and nobody has one yet: without it even the subscription's owner is refused. The file it writes gives full access to the cluster, so keep it out of Git. For daily use, give people the role `Azure Kubernetes Service RBAC Cluster Admin` or a smaller one, and sign in with `kubelogin`.

**Check:** every node is `Ready`. A timeout means your IP is not in `api_server_authorized_ips`.

## 4. Install Argo CD

```bash
cd ../argocd
terraform init \
  -backend-config="resource_group_name=<state resource group>" \
  -backend-config="storage_account_name=<state storage account>" \
  -backend-config="container_name=<state container>" \
  -backend-config="key=argocd.tfstate" \
  -backend-config="use_azuread_auth=true"
terraform plan -out=argocd.tfplan -var kubeconfig_path="$KUBECONFIG"
terraform apply argocd.tfplan
```

**Check:** `kubectl -n argocd get pods` shows every pod `Running` and ready.

## 4b. Create OpenBao's unseal key

The platform keeps its secrets in OpenBao, and OpenBao cannot start without a random key in the Secret `openbao/openbao-unseal-key`. Create it **before** the applications sync, or OpenBao never starts, nothing that reads a secret becomes healthy, and step 6 fails (run 51131814108 on #2353). The scripts use whatever cluster `kubectl` points at, so set it explicitly and check first:

```bash
cd ../..                              # back to the folder that holds fawkes-src and my-infra
export KUBECONFIG="$PWD/my-infra/kubeconfig"   # the file from step 3
kubectl config current-context        # must be your new cluster
./fawkes-src/scripts/bootstrap-secrets.sh
```

**Check:** the script prints `created openbao/openbao-unseal-key`. Run again, it prints `keep` and changes nothing. **Back this Secret up once, apart from the cluster, and never delete it or OpenBao's volume**: without it the stored secrets cannot be read.

## 5. Point Argo CD at the release

`platform/bootstrap/` in the release tells Argo CD which applications to install. By default it follows the newest Fawkes code (`HEAD`), not your release. Make your own copy and set two values. Run this from the folder that holds `fawkes-src` and `my-infra`:

```bash
cp -R fawkes-src/platform/bootstrap my-infra/bootstrap
sed -i.bak -E 's/fawkesRevision: HEAD/fawkesRevision: v0.4.10/' \
  my-infra/bootstrap/platform-applicationset.yaml my-infra/bootstrap/path-based-applications.yaml
sed -i.bak -E 's/postgresBackups: .*/postgresBackups: "false"/' my-infra/bootstrap/path-based-applications.yaml
rm my-infra/bootstrap/*.bak
```

`path-based-applications.yaml` now holds:

```yaml
- fawkesRevision: v0.4.10
  postgresBackups: "false"
```

Leave `postgresBackups` at `"false"` until this cluster has a backup store: a database that names a store it does not have never starts. To turn backups on later, run `./fawkes-src/scripts/create-backup-store.sh <storage account> aks`, then set it to `"true"` and apply again as below.

Commit `my-infra/bootstrap` and have the change reviewed. Then apply it once. This is the only `kubectl apply` in the install: nothing watches this folder, so Argo CD cannot pick it up by itself (`docs/KNOWN_LIMITATIONS.md`, KL-14).

```bash
kubectl config current-context        # must be your new cluster
kubectl apply -k my-infra/bootstrap
```

**Check:** `kubectl -n argocd get applications -o custom-columns=NAME:.metadata.name,REV:.spec.source.targetRevision` shows `v0.4.10` for every application that comes from github.com/paruff/fawkes.

## 5b. Store the platform's secrets

Once Argo CD has started OpenBao (`kubectl -n openbao get pods` shows `openbao-0` ready), store the generated secrets. External Secrets copies each one into the Kubernetes Secret of the same name:

```bash
./fawkes-src/scripts/store-secrets.sh
```

A few values no script can generate: GitHub OAuth and tokens, a Slack webhook. Put each in by hand: step 0 printed the lines for the ones your config names, for example `./fawkes-src/scripts/put-secret.sh fawkes dora-metrics-github-token token=-` (it reads the value from stdin; see `docs/how-to/security/secrets-management.md`). Until you do, the applications that read them stay `Degraded`; that is expected, not a failed install.

**Check:** `kubectl get externalsecret -A` shows `SecretSynced` for the secrets you stored.

## 6. Verify

```bash
kubectl -n argocd get applications
```

**Check:** every application reaches `Synced` and `Healthy`. Some take 10 to 20 minutes. Applications that wait for a secret you have not put in yet (step 5b) stay `Degraded`; record which. Record any other that does not, after checking [a fresh cluster that does not converge](bootstrap-failures.md).

### Applications the bootstrap leaves out

These are in `platform/apps/` but are not installed, on purpose. Do not count them as missing. A test keeps this list complete.

| Application file | Why it is left out |
| --- | --- |
| `platform/apps/cert-manager/cluster-issuers-application.yaml` | Needs your email address and DNS domain in the issuer files first: see `platform/apps/cert-manager/README.md`. |
| `platform/apps/chaos-mesh/chaos-mesh-application.yaml` | An add-on that runs a privileged pod on every node. Install it by hand when you want it: see [chaos testing](chaos-testing.md). |
| `platform/apps/chaos-mesh/chaos-mesh-experiments-application.yaml` | Needs Chaos Mesh, above. |
| `platform/apps/kyverno/kyverno-policies-application.yaml` | Would reject workloads that break a policy. The bootstrap installs `kyverno-policies-audit`, which only reports them. |
| `platform/apps/sealed-secrets/sealed-secrets-application.yaml` | Secrets come from OpenBao through External Secrets instead (ADR-037). |
| `platform/apps/sonarqube-application.yaml` | The golden-path pipeline scans with SonarCloud, so a self-hosted server is not needed. |

### Size and cost after the install

A release check installed `v0.4.10` on 1 January 2027 and reached 35 applications on four `Standard_D4ads_v6` nodes: one system and three user nodes, the smallest size this runbook allows. Four of those nodes cost about **$22 a day in East US 2** and **$26 a day in West Europe** (pay-as-you-go list price, January 2027). Disks, the load balancer and network traffic are extra, and each node the autoscaler adds costs a quarter as much again. Tear the cluster down when you finish testing.

## Tear down

Destroy in reverse order, `argocd` then `aks`, with `terraform plan -destroy -out=...` and read it first. Do not delete the state storage until both are destroyed.

## Result log (fill in on the issue, not here)

Whoever follows this runbook for the first time posts a comment on #2353 with:

| Item | Value |
| --- | --- |
| Your GitHub login (not the author) | |
| Tag used | |
| Date and total time | |
| Steps that failed or were unclear | |
| Applications not Synced and Healthy at the end | |
| Cluster torn down? | |
