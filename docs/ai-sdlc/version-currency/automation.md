# Update automation: what is covered (#2366 step 4, #2386)

Read from `.github/dependabot.yml` and `renovate.json` on 2027-01-02. Renovate
runs only once a maintainer installs the Renovate GitHub App, so its column is
what the configuration asks for. It has **not** been trialled on this repository.

## The rule: one bot per file and kind of version

Dependabot keeps everything `dependabot.yml` lists. Renovate takes only what no
Dependabot entry reads, so no version gets two PRs:

- Renovate never enables the managers for the ecosystems Dependabot owns:
  GitHub Actions, pip, Terraform and pre-commit.
- Where both could read a file, Renovate steps aside: it ignores
  `services/mcp-k8s-server/` (Dependabot `docker`) and turns npm off in
  `design-system/` (Dependabot `npm`). It still updates the two
  `design-system` Dockerfiles, which no Dependabot entry reads.
- In workflow files, Dependabot reads only `uses:` lines; Renovate reads only
  the tool versions listed below.

When a directory is added to `dependabot.yml`, remove it from Renovate in the
same PR (`ignorePaths`, or a `packageRules` entry with `enabled: false`).

Dependabot's `docker` ecosystem can also read image tags in Kubernetes
manifests, and it has `helm` and `docker-compose` ecosystems, once a directory
is listed. So Dockerfiles, manifest images, npm and Go modules are split by
directory, not by what each bot can read. Argo CD chart versions, shell
variables, Terraform variable defaults and workflow tool inputs have no
Dependabot ecosystem at all.

## Who updates what

| Where versions live | Dependabot | Renovate |
|---|---|---|
| GitHub Actions (`uses:`) | yes, weekly | no |
| pre-commit hooks | yes, monthly | no |
| Python `requirements*.txt`, `pyproject.toml` | repository root (`/`) only | no |
| Terraform providers and modules | `infra/terraform`, `infra/aws`, the Azure root, modules, examples and spike | no |
| Dockerfile `FROM` | `services/mcp-k8s-server` only | every other Dockerfile (`dockerfile` manager) |
| npm `package.json` | `design-system` only | `services/fawkes-devex-service/focalboard/widget`, `templates/nodejs-service/skeleton` |
| Go modules | no | `go.mod`, `tests/terratest/go.mod`, with `go mod tidy` |
| Argo CD Application chart `targetRevision` | no ecosystem | `*-application.yaml`, `helm-release.yaml` (`argocd` manager) |
| `image:` lines in manifests, Tekton tasks and pipelines, templates | no directory listed | `platform/`, `templates/`, `services/`, `extensions/` (`kubernetes` manager) |
| `scripts/dev-up.sh` `*_CHART_VERSION` | no ecosystem | argo-cd, backstage, kube-prometheus-stack (regex) |
| Argo CD chart in Terraform (`chart_version` defaults, tfvars and README examples) | no (not a provider or module) | regex; same PR as `dev-up.sh` |
| Terraform CLI: `TF_VERSION`, `terraform_version:`, the ignite image's `TERRAFORM_VERSION` | no ecosystem | regex; one PR |
| `tflint_version:`, setup-trivy `version:` | no ecosystem | regex; Trivy shares one PR with the Tekton Trivy image |
| `GH_VERSION` in the dora-metrics image, `tests/bats/install-bats.sh` | no ecosystem | regex |

Not read by either: `platform/apps-deferred/`, vendored Tekton YAML
(`platform/apps/tekton/upstream/`), Kubernetes and AKS versions, the k3s image,
the `kubectl` version in images (it follows the cluster's minor), cosign and
OS package versions set by `ARG` in the ignite and NAS runner images, Python
requirements outside the root (ADR-034 exception, one pin set per service
until #2299 and #2300), Terraform directories Dependabot does not list
(`infra/terraform/argocd`, `infra/terraform/modules/argocd-helm`, the AWS and
GCP modules and their examples, `infra/azure-argocd`, `infra/aws/bootstrap`,
`platform/networking/loadbalancer-provisioning`), Compose files, `repository:`
and `tag:` pairs in Helm values, and other workflow inputs (`go-version`,
`node-version`, `python-version`, `GITLEAKS_VERSION`, kustomize, yq, conftest,
Helm, Argo CD CLI and kubeconform installs).

## Holds and groups in `renovate.json`

- Every update waits 7 days (ADR-040); a major waits 30 days and needs a tick on
  the Dependency Dashboard. Security fixes do not wait.
- Python images stay below 3.14, as `dependabot.yml` holds `mcp-k8s-server`.
- The Kyverno chart stays below 3.10.0, which stops running the `kyverno.io`
  policies (inventory exception).
- `python` and `docker.io/library/python` share one PR, and so do the two
  spellings of `node`, so the ADR-040 guard sees one version.
- Images this repository builds (`ghcr.io/paruff/*`, tagged by commit) and
  template placeholders are not updated.

Two components are still split between the bots, so the version guard
(`tests/unit/test_version_pins.py`) can fail on one bot's PR until a person
brings the other files along: `python:*-slim` (Dependabot in `mcp-k8s-server`,
Renovate elsewhere) and gitleaks and golangci-lint (Dependabot's pre-commit
hooks; their workflow, Tekton and Makefile copies).

## What installing the Renovate app would start

- **No onboarding PR.** `renovate.json` is already on `main`, so Renovate
  treats the repository as configured and starts at once.
- **One issue, "Dependency Dashboard".** It lists every dependency found,
  updates waiting out the 7 or 30 days, majors waiting for approval, and any
  lookup failures.
- **Update PRs**, at most 2 an hour and 10 open at once, labelled
  `dependencies` and `renovate`, with `chore(deps):` or `fix(deps):` commits.
  Each PR updates one dependency in every file that sets it, except these groups:
  - **python image**: every Dockerfile and Tekton step on `python`, including
    3.11 to 3.13 in the data-quality extension (#2379); the guard's
    `image:python-slim` exception must change in the same PR;
  - **node image**: the design-system Dockerfile and the Tekton Node.js step;
  - **trivy**: the Tekton Trivy image and the setup-trivy install.
- **Likely first PRs**, from the versions in [inventory.md](inventory.md) (not
  read live): the Argo CD chart (10.20.9 to at least 10.20.12, across
  `dev-up.sh`, both `variables.tf` and the examples), Argo Rollouts,
  the OpenTelemetry Collector chart, SonarQube, the Terraform CLI if newer than
  1.17.3, Go module updates (terratest, hcl, testify, OpenFeature), and npm
  updates in the Focalboard widget and the Node.js template.
- **Waiting for approval on the dashboard**: majors, such as
  kube-prometheus-stack 94 and React 19 in the Focalboard widget.

Renovate PRs that change `.github/workflows/` still need a maintainer review
(AGENTS.md §6).

## Validation

`renovate.json` passes JSON parsing and the Renovate schema vendored in
check-jsonschema 0.40.0. The regex managers were tested against the files they
read (each matches only the lines named above, none on a `uses:` line or a
`${{ }}` expression), and the patterns avoid lookarounds, which Renovate's RE2
engine does not support. `renovate-config-validator --strict` was not run,
because it is not installed here.
