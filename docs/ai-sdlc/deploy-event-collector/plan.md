# Plan: a collector of its own for the public deploy event endpoint

**Issue:** #4064 | **Milestone:** 1.0 Come as you are | **Follows:** #3179
([its plan](../dora-any-pipeline/plan.md)) | **Checked against:** `main` at `d1ba45340`, and
fawkes-dev-aks read-only, 2027-01-01

## Objective

`https://otlp.platform.ufawkes.dev/v1/metrics` is served by one small pod that isn't root, mounts nothing from the
node and has no Kubernetes API token. The collector on every node goes back to cluster-internal traffic only. Senders
change nothing: same URL, same token.

## What is true today

- The node collector (`otel-collector`, a DaemonSet) serves the endpoint. It runs as root and mounts the node's pod
  logs, because reading them needs both. Its service account can read pods, nodes and ConfigMaps in every namespace.
- **Two ingresses can't share the address.** ingress-nginx's admission webhook is on and fails closed. It rejects a
  second ingress for the same host and path, so the old one must go first.
- **Argo CD prunes last** (`PruneLast=true`). If one change removes the ingress and edits the DaemonSet, the old
  ingress stays until every node's pod has restarted.
- The TLS Certificate belongs to the old ingress and is deleted with it.

## Design

A second Application, `deploy-event-collector`, in `monitoring`. Same chart (`opentelemetry-collector` 0.182.0) and
image as the node collector.

| Part | Setting |
| --- | --- |
| Workload | Deployment, one replica, rolling update. 20m CPU and 128Mi requested, 200m and 384Mi limits |
| Security | User 10001, read-only root filesystem, every capability dropped, `RuntimeDefault` seccomp, no host mounts |
| Kubernetes API | No ClusterRole, and the service account token isn't mounted |
| Config | Only what the endpoint uses today: `otlp/external`, `metrics/cdevents` and its processors, the token check, and a health check. The chart's default receivers and pipelines are off |
| Token | The same `otel-ingest-token` Secret, mounted as a file and optional, so a missing token means 401, not a crash |
| Ingress | Today's host, path, limits and issuer, with a new TLS Secret, `deploy-event-tls` |

**Tried locally, 2027-01-01,** with the rendered chart config in the 0.165.0 image, as user 10001 with a read-only
filesystem, and Prometheus 3.5.4:

- A wrong token got 401, and a metric that isn't `cdevents.*` was never stored.
- One event counted once. The same event sent again in a later batch still counted once.
- Two deploys counted as 2 when the pod was replaced and its node name changed between them.
- It used 151 MiB, so the limit here is higher than the 256Mi tried.

The chart renders five objects, and none is a ClusterRole. Turning off only the DaemonSet's ingress changes no pod.

## Decisions

| ID | Question | Answer | Who |
| --- | --- | --- | --- |
| D1 | May this add an Argo CD Application? | Yes | Owner, 2027-01-01 (#4064) |
| D2 | May it edit the node collector's Application and the platform ApplicationSet? | Yes: batches 1 to 3 need it | Proposed |
| D3 | One replica or two? | One. The rules count samples per node name, so two would also count correctly, but a few events a day don't need it | Proposed |
| D4 | Is a short outage at the switch acceptable? | Yes, a few minutes, at a time with no deploys. Avoiding it needs a second hostname or hand-made changes on the cluster | Proposed |
| D5 | Should senders retry? | Only when the event surely didn't arrive: curl exit 6 or 7, or HTTP 503, up to 3 tries; never after a timeout, 500, 502 or 504. A resent event counts once only on the same pod: on another pod it is a new `host_name` series and `count_over_time` counts it again | Owner, 2 January 2027 (Slack, 4064 q1, option 1) |

Merging this plan accepts D2 to D5.

## Batches

One PR each, tests first. Each also updates this table.

| # | Change | Files | Needs |
| --- | --- | --- | --- |
| 1 | The new collector, **without an ingress**, listed in the ApplicationSet. Nothing public changes. Then the checks below run on AKS through a port-forward | `platform/apps/opentelemetry/deploy-event-collector-application.yaml`, `platform/bootstrap/platform-applicationset.yaml`, `tests/unit/test_deploy_event_collector.py`, `platform/apps/opentelemetry/README.md` | This plan |
| 2 | **The switch.** The ingress is turned off on the DaemonSet and on for the new collector, and nothing else changes | both Applications, `tests/unit/test_otel_collector_config.py`, `tests/unit/test_deploy_event_collector.py` | 1 checked on AKS |
| 3 | The DaemonSet loses `otlp/external`, `metrics/cdevents`, their processors, the token check, port 4319 and the token volume. A test fails if it gets an ingress again | the DaemonSet's Application, `tests/unit/test_otel_collector_config.py` | 2 checked on AKS |
| 4 | Retry only when the event surely didn't arrive (D5) in the adopter guide, and the same in uFawkes.dev's `send-deploy-event.sh` as its own PR | `docs/how-to/observability/send-deploy-events.md`, `tests/unit/test_send_deploy_events_doc.py` | 2 |

**How the switch goes.** The ApplicationSet updates both Applications from the same commit. Argo CD deletes the old
ingress within seconds, because no pod changes. Creating the new one may be rejected until then; Argo CD retries five
times over about 2.5 minutes. cert-manager then issues the new certificate, normally in a minute or so. Until it does,
senders fail on TLS. If the retries run out, press Sync on `deploy-event-collector`.

**Rollback.** Batch 2: revert it. The DaemonSet can still serve the endpoint until batch 3 merges. Batch 3: revert it
first, then batch 2.

## Verification Strategy

| #4064 item | Type | How it is proven |
| --- | --- | --- |
| Not root, read-only, no host mounts, no API access | Unit, then live | `test_deploy_event_collector.py` reads the values. On AKS, the running pod's spec shows the same |
| Gone from the DaemonSet, and can't come back | Unit, then live | `test_otel_collector_config.py` lists the only allowed pipelines and ports, and fails on an ingress or the token volume |
| Same URL and token | Live | uFawkes.dev's next push deploy reaches Prometheus with no change in that repo |
| No token gets 401, and other metrics are dropped | Unit, then live | The unit tests for the token check and filter move to the new collector. On AKS: one request without the token, and one `fawkes.filter.check` metric that must not appear in Prometheus |
| One `test` event arrives once | Live | After batches 1 and 2, `count_over_time(cdevents_service_deployed_total{service="cdevents-check"}[15m])` is 1 |
| The count is right after a move to another node | Rule test | `dora_rules_test.yml` already has one service's events from two `host_name` values |
| The chart output is valid | Render | `helm template` and `kubeconform -strict` output in each PR |
| The certificate is valid | Live | After batch 2, `curl` verifies TLS and the `deploy-event-tls` Certificate is Ready |

Each unit test is seen failing before its change. k3s-lan gets the same Applications. Its ingress has no trusted
certificate today (#2629), so the public checks run on AKS only.

## Progress

- 1 Jan 2027, batch 1 (#4068). Merging it installed nothing: `platform/bootstrap/` is applied by hand (KL-14), which
  this plan had missed. The owner approved applying `platform-applicationset.yaml` to fawkes-dev-aks. There the pod
  runs as user 10001 with no role and no API token. No token and a wrong token got 401, an unrelated metric never
  reached Prometheus, and one `test` event counted once. k3s-lan has not had the file applied.
- 1 Jan 2027, batch 2 (#4069): the switch. It edits only Applications already listed, so it needs no manual apply on AKS.
  k3s-lan loses its ingress for this address until the file is applied there. That ingress never had a trusted
  certificate, and the LAN check uses a port-forward.
  On fawkes-dev-aks the address was down for about 20 seconds, and the new certificate was valid as soon as it was
  back. Through the public address, no token and a wrong token got 401, a body over 64 KB got 413, an unrelated metric
  never reached Prometheus, and one `test` event counted once.
- 1 Jan 2027, batch 3: the node collector loses the endpoint's receiver, pipeline, port and token. Its tests list the
  ports and receivers it may have, and fail on an ingress. Every node's collector restarts, one at a time.

## Not included

- A NetworkPolicy that lets the new pod reach only Prometheus. It would limit what a compromised pod could do, but
  whether AKS enforces network policies here hasn't been checked.
- One token per team. #4057 left that question open.
- The old `otel-ingest-tls` Secret. cert-manager leaves it behind; the owner can delete it after batch 3.
