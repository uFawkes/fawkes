# Deployment configuration — design note (#3076)

Companion to [ADR-045](../../adr/ADR-045-deployment-config-in-adopter-repo.md), accepted
2026-12-24. It answers the four questions the goal asked.

## Who writes it, and when

The adopter, once, before the first deploy, and again whenever a choice changes. #3080 will add
a guided command that writes it; until then it is written by hand against the schema (#3077).
It is committed in the adopter's own deployment repo. Fawkes itself is its own first adopter:
this deployment's file lives in this repo as the worked example below and the first fixture.

## Where it is stored

In the adopter's repo, next to the Fawkes release tag they pin (ADR-044). The Fawkes repo holds
only the schema, the renderer, an annotated example and the defaults. The renderer's output
(Terraform variables, Helm and Kustomize overlays, and the list of apps for Argo CD) is
committed in the same repo, so Argo CD and CI-gated Terraform apply what Git shows.

## What it contains

```yaml
schemaVersion: v1alpha1          # the renderer refuses unknown versions
deployment: {name, environment}  # for example ufawkes-dev, dev
domain: {base, tlsIssuer}        # platform.ufawkes.dev, letsencrypt-prod
cloud: {provider, region, ...}   # azure | aws | gcp | none; provider-specific block follows
gitHost: {kind, org, ...}        # github | gitlab
registry: {host, org}            # any OCI registry (ADR-042)
secretStore: {kind, ...}         # openbao (ADR-037) or an external one
services:                        # one entry per optional service
  <name>: {mode, endpoint?, secretRefs?}   # mode: self-hosted | saas | disabled
```

Secrets are never values here, only OpenBao paths (`secretRefs`).

## Does SaaS or self-hosted change what gets deployed?

Yes. `self-hosted` renders an Argo CD Application from `platform/apps/<name>`; `saas` renders no
Application but supplies `endpoint` and `secretRefs` to the apps that call it; `disabled`
renders nothing. The renderer writes the list of apps that an ApplicationSet reads, so the
decision is visible in Git.

## Out of scope

- Terraform modules are parameterised by the file, not chosen by it. The cloud selects which
  root under `infra/` the adopter applies; no abstraction layer over clouds.
- Running the renderer in-cluster, or anything that changes the config at runtime.
- Migrating existing hardcoded values: that is #3078 onward, one value per PR.

## Worked example: this deployment (GitHub and Azure)

| Hardcoded today (from #3076) | Config key that supplies it |
| --- | --- |
| Tekton Ingress host `hooks.platform.ufawkes.dev` | `domain.base` with a `hooks.` prefix rule |
| `infra/azure-argocd/values-aks.yaml` Argo CD URL | `domain.base`, `services.argocd.endpoint` |
| Grafana host in `prometheus-application.yaml` | `domain.base`, `services.grafana.endpoint` |
| Ingress allowlist of GitHub webhook IP ranges | `gitHost.kind: github`; the renderer picks the range list for the kind |
| `github-push-listener` EventListener | `gitHost.kind`; one listener skeleton per kind (#3079 adds GitLab) |
| Backstage template `github:webhook` step | `gitHost.kind`; template step chosen per kind |
| `GITHUB_*` secrets | `secretStore` paths in `gitHost.secretRefs` |
| Cert issuer `letsencrypt-prod` | `domain.tlsIssuer` |
| Azure resources in `infra/azure*` | `cloud.provider: azure` selects the root; `cloud.region` and the rest become tfvars |
| Container registry GHCR | `registry.host: ghcr.io`, `registry.org` |
| OpenBao as secret store | `secretStore.kind: openbao` |
| `platform-endpoints.yaml` (done in #3075) | rendered from `domain.base` and `gitHost` |

```yaml
schemaVersion: v1alpha1
deployment: {name: ufawkes-dev, environment: dev}
domain: {base: platform.ufawkes.dev, tlsIssuer: letsencrypt-prod}
cloud: {provider: azure, region: <from infra variables>}
gitHost: {kind: github, org: uFawkes}
registry: {host: ghcr.io, org: paruff}
secretStore: {kind: openbao}
services:
  sonarqube: {mode: saas, endpoint: https://sonarcloud.io, secretRefs: [fawkes/sonarqube-scan-token]}
  grafana: {mode: self-hosted}
```

## What the linked issues depend on

Issue 3077 depends on the key list above; 3078 on the stored-in-adopter-repo and the
self-hosted rule; 3079 on `gitHost.kind`; 3080 and 3081 on the schema. Each cites
ADR-045.

## Field table (decided by the owner, 2026-12-26)

Built for #3077 from this note, ADR-045 and issue #3077; the owner decided the open cells on
2026-12-26. `schemas/fawkes-config.v1alpha1.schema.json` and `scripts/validate-config.py` encode it.

General rules already decided:

- Unknown keys are rejected (#3077, CONTEXT: "Reject unknown keys"). The `...` in the outline
  above therefore has to be filled in before the schema can be written.
- No secret values anywhere in the file, only paths (ADR-045, For agents; "Secrets are never
  values here" above).

Path note: #3077 lists `docs/ai-sdlc/deployment-config-schema/` in its BOUNDARIES; this note
and ADR-045 live in `docs/ai-sdlc/deployment-config/`. #3077's docs use this folder (owner, 2026-12-26).

| Path | Type | Required? | Allowed values or format | Source | Decision |
| --- | --- | --- | --- | --- | --- |
| `schemaVersion` | string | Yes | `v1alpha1` only | Outline: "the renderer refuses unknown versions"; ADR-045 Rationale: "the file has a `schemaVersion`" | None |
| `deployment.name` | string | Yes | Example `ufawkes-dev` | Outline; worked example | DNS-1123 label, at most 63 (owner, 2026-12-26) |
| `deployment.environment` | string | Yes | Example `dev` | Outline; worked example | Free text, non-empty (owner, 2026-12-26) |
| `domain.base` | hostname | Yes | Example `platform.ufawkes.dev`; hosts are derived from it (`hooks.` prefix, Argo CD, Grafana, `platform-endpoints.yaml`) | Outline; mapping table; #3077 CONTEXT: "Reject ... a missing domain" | None |
| `domain.tlsIssuer` | string | Yes | cert-manager issuer name, example `letsencrypt-prod` | Outline; mapping row "Cert issuer" | ClusterIssuer name (owner, 2026-12-26) |
| `cloud.provider` | enum | Yes | `azure`, `aws`, `gcp`, `none` | Outline; mapping row: "selects the root" under `infra/` | `azure`, `aws`, `none` (an existing cluster Fawkes does not provision); `gcp` rejected (owner, 2026-12-26) |
| `cloud.region` | string | Unless `none` | Provider's region name; the worked example has only `<from infra variables>` | Outline; worked example; mapping: "`cloud.region` and the rest become tfvars" | Free text (owner, 2026-12-26) |
| `cloud.<provider-block>` | object | No | Undefined | Outline: "provider-specific block follows"; mapping: "the rest become tfvars" | `cloud.azure` / `cloud.aws`, keys = that root's input variables, unknown keys rejected (owner, 2026-12-26) |
| `cluster.architectures` | list | No | `amd64`, `arm64`; default both | #3506: a build that waits for a missing architecture times out | Both: one two-platform image. One: a single build. It says what nodes the cluster has and does not place pods (owner, 2026-12-28) |
| `gitHost.kind` | enum | Yes | `github`, `gitlab` | Outline; mapping rows (webhook ranges, listener, template step); ADR-045 Implementation: GitLab is #3079 | `github` only in `v1alpha1` (owner, 2026-12-26) |
| `gitHost.org` | string | Yes | Example `paruff` | Outline; worked example | One segment; `group/sub` only for `gitlab` (owner, 2026-12-26) |
| `gitHost.secretRefs` | map | Yes | Secret-store paths for the `GITHUB_*` secrets | Mapping row only; not in the outline | Map: `token`, `webhookSecret`, each a path as in `services.<name>.secretRefs` (owner, 2026-12-26) |
| `gitHost.<other>` | undefined | No | Outline has `...` | Outline | None in `v1alpha1` (owner, 2026-12-26) |
| `registry.host` | hostname | Yes | Any OCI registry, example `ghcr.io` | Outline; ADR-042; mapping row | `host` or `host:port` (owner, 2026-12-26) |
| `registry.org` | string | No | Example `paruff` | Outline; mapping row | Optional (owner, 2026-12-26) |
| `secretStore.kind` | enum | Yes | `openbao`, or "an external one" (unnamed) | Outline; ADR-037 | `openbao` only (owner, 2026-12-26) |
| `secretStore.<other>` | undefined | Yes for `openbao` | Outline has `...` | Outline; ADR-045 For agents names "secret-store address" as a value that must come from the schema | `address` (URL, today `http://openbao.openbao.svc:8200`) and `mount` (today `secret`) (owner, 2026-12-26) |
| `services` | map: name to object | No | "one entry per optional service" | Outline | Keys must name a `platform/apps/<name>` directory (validator); an unlisted service gets the Fawkes default (owner, 2026-12-26) |
| `services.<name>.mode` | enum | Yes | `self-hosted`, `saas`, `disabled` | Outline (only `endpoint?` and `secretRefs?` are marked optional); "Does SaaS or self-hosted change what gets deployed?"; ADR-045 For agents | None |
| `services.<name>.endpoint` | URL | For `saas` | Example `https://sonarcloud.io` | Outline; `saas` "supplies `endpoint` and `secretRefs`"; mapping rows give `services.argocd.endpoint` and `services.grafana.endpoint` for self-hosted apps | `https://` only; optional for `self-hosted`, rejected for `disabled` (owner, 2026-12-26) |
| `services.<name>.secretRefs` | list of strings | For `saas` | OpenBao paths, example `fawkes/sonarqube-scan-token` | Outline; "Secrets are never values here, only OpenBao paths"; ADR-045 For agents: "OpenBao paths only" | `<folder>/<name>`, no mount, no `data/` (owner, 2026-12-26) |

### Unsupported combinations

Issue #3077 asks the validator to reject "a combination the design lists as unsupported"; this note
lists them here. The validator rejects 2 to 9; 1 is not a rule, since `none` is an existing
cluster (owner, 2026-12-26).

1. Not rejected: `cloud.provider: none` with any service `mode: self-hosted` (#3077's example "a
   self-hosted choice with no cluster to host it").
2. Rejected: `mode: saas` with no `endpoint`.
3. Rejected: `mode: disabled` with an `endpoint` or `secretRefs`.
4. Rejected: `mode: self-hosted` for a name with no `platform/apps/<name>` directory, since that is
   what it renders from ("Does SaaS or self-hosted change what gets deployed?").
5. Rejected: `secretStore.kind` other than `openbao` with any `secretRefs`, since ADR-045 says the
   file holds "OpenBao paths only".
6. Rejected: `secretStore.kind: openbao` with `services.openbao` set to `saas` or `disabled`
   (`platform/apps/openbao` exists).
7. Rejected: `services.argocd` set to `saas` or `disabled`.
8. Rejected: `services.harbor` set to `saas`, since ADR-042 offers Harbor "only as an optional
   self-hosted deployment".
9. Rejected: `cloud.provider: gcp` while no `infra/gcp` root exists.
