---
title: Supported Tools
description: The tools Fawkes works with, how deep each integration goes, and the standard it uses
---

# Supported tools

Keep the tools your team has. This page lists each one Fawkes supports, how deep the support goes today, and the
standard behind it.

## Depths

| Depth | What you get | What it needs from you |
| --- | --- | --- |
| link | Your service's page in the portal links to the tool | A link in `catalog-info.yaml`: [register your repo](../how-to/register-an-existing-repo.md) |
| status | The page shows live data from the tool | Not available for any tool yet |
| DORA | The tool's deploys or runs count in the [DORA metrics](../METRICS.md) | Nothing for Argo CD and Tekton, which Fawkes runs. For any other tool, a deploy event after each production deploy |

A deploy event is a CDEvents `service.deployed`, sent as OpenTelemetry metrics. It gives deployment frequency, change
failure rate and change lead time. Until the public endpoint in
[#3179](https://github.com/uFawkes/fawkes/issues/3179) is live, only a runner that can reach the cluster can send one.

## Tools

The standard is the one Fawkes uses at the depth shown, or the one a deeper integration would use where the depth is
link. A link itself is only a URL.

| Tool | Link type | Depth | Standard |
| --- | --- | --- | --- |
| GitHub | `source-control` | link | Git, REST API |
| GitLab | `source-control` | link | Git, REST API |
| Bitbucket | `source-control` | link | Git, REST API |
| Azure Repos | `source-control` | link | Git, REST API |
| GHCR | `container-registry` | link | OCI Distribution API |
| Harbor | `container-registry` | link | OCI Distribution API |
| Docker Hub | `container-registry` | link | OCI Distribution API |
| ECR | `container-registry` | link | OCI Distribution API |
| ACR | `container-registry` | link | OCI Distribution API |
| Artifactory | `container-registry` | link | OCI Distribution API |
| Jira | `planning` | link | REST API |
| GitHub Issues | `planning` | link | REST API |
| GitHub Projects | `planning` | link | REST API |
| Linear | `planning` | link | REST API |
| Azure Boards | `planning` | link | REST API |
| GitHub Actions | `ci` | link, DORA | CDEvents, REST API |
| GitLab CI | `ci` | link, DORA | CDEvents, REST API |
| Jenkins | `ci` | link, DORA | CDEvents, REST API |
| Azure Pipelines | `ci` | link, DORA | CDEvents, REST API |
| CircleCI | `ci` | link, DORA | CDEvents, REST API |
| Tekton | `ci` | link, DORA | Prometheus metrics |
| Argo CD | `cd` | link, DORA | Prometheus metrics |
| Flux | `cd` | link, DORA | CDEvents, REST API |
| Spinnaker | `cd` | link, DORA | CDEvents, REST API |
| Octopus | `cd` | link, DORA | CDEvents, REST API |
| Prometheus | `observability` | link | OpenTelemetry, PromQL |
| Grafana | `observability` | link | OpenTelemetry, PromQL |
| Datadog | `observability` | link | OpenTelemetry, PromQL |
| New Relic | `observability` | link | OpenTelemetry, PromQL |
| Dynatrace | `observability` | link | OpenTelemetry, PromQL |
| Splunk | `observability` | link | OpenTelemetry, PromQL |
| PagerDuty | `on-call` | link | REST API, webhooks |
| Opsgenie | `on-call` | link | REST API, webhooks |
| incident.io | `on-call` | link | REST API, webhooks |
| Grafana OnCall | `on-call` | link | REST API, webhooks |
| SonarQube | `code-quality` | link | SARIF, REST API |
| Snyk | `code-quality` | link | SARIF, REST API |
| Trivy | `code-quality` | link | SARIF, REST API |
| Dependabot | `code-quality` | link | SARIF, REST API |

Argo CD counts deployment frequency and change failure rate. Tekton counts pipeline run time, which isn't DORA's change
lead time.

A tool that isn't listed can still have a link: use the closest link type.

`tests/unit/test_supported_tools_doc.py` fails when this table and the shipped configuration disagree.
