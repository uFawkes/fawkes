---
title: Configure a Fawkes Deployment from an Example
description: Copy an example deployment config, edit it for your domain and accounts, validate it and render it into platform/
---

# Configure a Fawkes Deployment from an Example

## Goal

Describe your deployment (domain, cloud, Git host, registry and secret store) in one `fawkes.config.yaml`,
check it against the schema, and write its values into the platform manifests. The format is set by
[ADR-045](../adr/ADR-045-deployment-config-in-adopter-repo.md).

## Prerequisites

- [ ] A fork or copy of the Fawkes repository
- [ ] Python 3.13 with `pyyaml`, and `check-jsonschema` on your `PATH` (`pip install check-jsonschema`)
- [ ] A DNS domain you control, a GitHub organization, and an OpenBao instance for secrets

## Choose an example

| Example | Git host | Cluster | What is verified |
| --- | --- | --- | --- |
| `examples/github-azure.fawkes.config.yaml` | GitHub | Azure (AKS) | The reference deployment runs this combination |
| `examples/github-aws.fawkes.config.yaml` | GitHub | AWS (EKS) | Validates and renders only; not deployed |
| `examples/github-self-hosted.fawkes.config.yaml` | GitHub | A cluster you already run | Validates and renders only; not deployed |

GitLab is not supported yet: the schema accepts only `gitHost.kind: github` until
[#3079](https://github.com/uFawkes/fawkes/issues/3079) adds it.

## Steps

### 1. Copy the example to the repository root

```bash
cp examples/github-azure.fawkes.config.yaml fawkes.config.yaml
```

### 2. Edit it for your deployment

Replace every placeholder:

- `deployment.name`: a lowercase name of at most 63 characters, such as `acme-prod`.
- `domain.base`: the domain your platform hosts live under. The Tekton webhook, for example, becomes `hooks.<domain.base>`.
- `domain.tlsIssuer`: the cert-manager ClusterIssuer that signs your certificates.
- `cloud.region`, and the optional `cloud.azure` or `cloud.aws` block for your Terraform inputs.
- `gitHost.org` and `registry.org`: your GitHub organization.
- `gitHost.secretRefs`: paths in your OpenBao mount, without the mount name in front.

Keep secrets out of this file. It holds only the paths where OpenBao stores them.

The field reference is in the [deployment config design](../ai-sdlc/deployment-config/design.md).

### 3. Validate it

```bash
python3 scripts/validate-config.py fawkes.config.yaml
```

Exit code 0 means valid. Exit code 1 prints each field that breaks the schema; fix them and run it again.

### 4. Render it into the platform manifests

```bash
python3 scripts/render-config.py fawkes.config.yaml
```

The renderer validates first and writes nothing if the config is invalid. It rewrites only the host,
issuer and allowlist lines it owns, and a second run changes nothing.

### 5. Review and commit both

```bash
git diff platform/
git add fawkes.config.yaml platform/
git commit -m "chore(config): set deployment config for acme-prod"
```

Commit the config and the rendered files together, so Argo CD deploys what the config says.

## Verify

```bash
python3 scripts/render-config.py fawkes.config.yaml && git diff --exit-code platform/
```

A clean second render with no diff means the committed manifests match your config.

## Limits today

- The renderer writes the Tekton webhook Ingress, the Backstage platform-endpoints ConfigMap, and the
  Backstage and Grafana hosts (their Ingress and the URLs each app serves itself at). Argo CD and Dex hosts
  are not rendered yet.
- `cloud.azure` and `cloud.aws` are checked against the schema, but the Terraform in `infra/` still reads its own `tfvars`.
