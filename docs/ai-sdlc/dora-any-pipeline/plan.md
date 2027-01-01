# Plan: DORA from any pipeline (#3179)

## Objective

A CI/CD tool Fawkes doesn't run, starting with GitHub Actions, sends a CDEvent per deploy, and the DORA rules count
it. The spike ([spike.md](spike.md)) proved the rules side. The owner picked option 2 for the end-to-end run (the
self-hosted `fawkes-lan` runner only) and asked for option 1, an ingress any adopter's CI can reach, as the 1.0 design.

## Tasks (each PR under 5 files)

| # | Task | Depends on |
|---|---|---|
| 1 | The collector turns delta sums into counters (`deltatocumulative` in the metrics pipeline), with a unit test | |
| 2 | A test workflow on `[self-hosted, fawkes-lan]` that port-forwards to the k3s-lan collector and sends one `service.deployed` data point per run. A workflow change, so it needs the owner's approval | 1 on k3s-lan |
| 3a | The sender keeps the environment (`deployment.environment.name`) and can send the change's lead time | 2 |
| 3b | `dora.yml` and its live copy count production deploy events: deployment frequency, change failure rate and lead time, with promtool tests. Edits an Argo CD Application, so it needs the owner's approval | 3a, owner |
| 3c | The DORA dashboard lists these services and shows the three metrics | 3b |
| 4 | Option 1, after the owner reviews the design below | 3b, owner |
| 5 | AC-CP-04: `docs/reference/supported-tools.md` lists each tool, its depth and its standard, with a test against the shipped template and rules | |

## Rules design (task 3b, replaces the spike's two rules)

The first live run (31 Dec 2026) showed the spike's rules would not work, for two reasons its promtool test hid.

- **The environment was lost.** The collector's `transform` sets `environment` to `development` on every metric, so
  `environment="production"` never matched. The event now uses OpenTelemetry's `deployment.environment.name`, which
  reaches Prometheus as `deployment_environment_name`.
- **One sample per deploy.** Prometheus gets a sample only when an event arrives. `increase()` returns nothing for a
  service's first deploy and 2.42 for two. `count_over_time()` returns 2, and a collector restart doesn't change it.

So task 3b:

- Counts events with `count_over_time(...[30d])`, summed over collector pods, production only, and names them
  `<service>-prod` with `phase` `Succeeded` or `Failed`, like an Argo CD app.
- Feeds that beside the Argo CD syncs into the existing `dora:deployment_frequency:*` and
  `dora:change_failure_rate:ratio30d*` rules. An app Argo CD already counts is not counted twice.
- Leaves the incident-based rules on Argo CD alone: Fawkes sees no incidents for these services yet.
- Takes the median lead time over the raw samples, pooled across collector pods with a 1-minute subquery.

Limits: two events for one service in the same 10-second batch and collector pod may count once. Two lead times in the
same minute keep the longer. A sender must send one event per deploy, not a counter it exports on a timer.

## 1.0 design: an OTLP ingress for adopters' CI (option 1)

The owner approved building this on 31 Dec 2026.

- **Receiver.** A second OTLP receiver, `otlp/external`, HTTP only, on its own port (4319), with the collector's
  `bearertokenauth` extension. The existing `otlp` receiver stays unauthenticated and cluster-internal, so nothing
  inside the cluster changes.
- **Pipeline.** A fourth pipeline, `metrics/cdevents`: `otlp/external` → `memory_limiter`, a `filter` that keeps only
  `cdevents.*` metrics, `deltatocumulative`, `batch` → `prometheusremotewrite`. An adopter's token can then write
  only CDEvents series, not any metric name.
- **Token.** `store-secrets.sh` generates `monitoring/otel-ingest-token` in each cluster's OpenBao, External Secrets
  syncs it, and the collector reads it from a mounted file. Adopters keep it as a CI secret. Rotating means a new
  value in OpenBao: the collector rereads the file, no restart needed (checked with the 0.165.0 image, 31 Dec 2026).
  On a cluster that already runs, `scripts/store-secrets.sh` must run once to create the token.
- **Ingress.** `otlp.platform.ufawkes.dev` on AKS, path `/v1/metrics` only, TLS from cert-manager, and an
  ingress-nginx rate limit. k3s-lan waits for its local-CA issuer (#2629).
- **Missing token.** The collector still starts, answers 401 on 4319, and reads the token once it appears.
- **Counters per pod.** The collector runs as a DaemonSet, so a deploy reaches whichever pod the Service picks. Each
  pod keeps its own counter, and this pipeline sets `host.name` to the pod's node, whatever the sender put there. The
  rules sum over `host_name`. The alternative is a one-replica gateway collector for external
  ingest, which keeps one counter but adds an Application. Recommendation: the DaemonSet first. Since 1 Jan 2027 that
  alternative is planned in [deploy-event-collector](../deploy-event-collector/plan.md) (#4064).
- **Sender.** One `curl` per deploy: an OTLP/HTTP JSON body with a monotonic sum, delta temporality, value 1,
  attributes `service`, `environment` and `outcome`.

## Verification Strategy

- Task 1: `tests/unit/test_otel_collector_config.py` checks the metrics pipeline runs `deltatocumulative` before the
  batcher, keeps a series for at least the 30-day DORA window, bounds the streams it tracks, and that collector pods
  label their own counters.
- Tasks 2 and 3: the series moves in k3s-lan's Prometheus after two workflow runs. Then the spike's promtool test runs
  in CI beside the other DORA rule tests.
- Task 3a: `tests/unit/test_send_deploy_event.py` fails if an event uses an attribute name the collector overwrites.
- Task 3b: `tests/prometheus/dora_rules_test.yml`, and `tests/unit/test_dora_rules_and_dashboards.py` keeps the live copy equal.
- Task 4: a request without the token gets 401, a non-`cdevents.*` metric with the token never reaches Prometheus,
  and a deploy event with it does.

## Progress

- 23 Dec 2026: task 1. `deltatocumulative` with `max_stale: 768h`, because at the default 5m every deploy more than
  5 minutes after the last would restart at 1 and `increase()` would stay 0, and `max_streams: 10000`. Negative
  control: `max_stale: 5m` fails the test.
- 23 Dec 2026: task 2. `scripts/send-deploy-event.py` sends one `service.deployed` as an OTLP/HTTP delta and waits
  for `cdevents_service_deployed_total` in Prometheus. It refuses `production` as the environment, so a check never
  counts as a real deploy (`tests/unit/test_send_deploy_event.py`, against a fake collector and Prometheus). The
  manual workflow `cdevents-lan-check.yml` runs it on the `fawkes-lan` runner through port-forwards.
- 31 Dec 2026: the first LAN run ([53022710432](https://github.com/uFawkes/fawkes/actions/runs/53022710432)) failed:
  `environment="test"` arrived as `development`. Task 3a fixes the sender. Sent twice to k3s-lan with it, first
  commits 3 and 5 hours old: the label stayed `test`, the count was 2 and the median lead time 4.0 hours.
- 31 Dec 2026: the owner approved tasks 3b and 4. Task 3b: three rules (`dora:event_deploys:count30d`,
  `dora:deploys:count30d`, `dora:event_lead_time_hours:p50_30d_by_service`) and four existing ones that now read the
  combined count. The promtool cases cover a first deploy, two collector pods, a counter restart, staging, a failed
  deploy and an app Argo CD already counts.
- 31 Dec 2026: task 3c. The Service list reads `dora:deploys:count30d`, and the four lead time panels add
  `dora:event_lead_time_hours:p50_30d_by_service`. The frequency and failure rate panels needed no new query.
