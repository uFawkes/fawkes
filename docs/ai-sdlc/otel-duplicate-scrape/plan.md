# Plan: collector duplicate scrape (#3899, part of #3813)

One batch: a `drop` relabel rule on `__meta_kubernetes_namespace` in
`platform/apps/opentelemetry/otel-collector-application.yaml`, with its unit test.

## Verification Strategy

| AC | How |
| --- | --- |
| AC1, AC2 | `tests/unit/test_otel_collector_config.py`, seen to fail before the edit |
| AC3 | Before merge: AKS targets for all eight `staging` and `prod` service jobs `up` (checked 2026-12-29) |
| Effect | After sync: `count({job="kubernetes-pods",namespace=~"staging\|prod"})` reaches 0 once old series age out; record head series and Prometheus restarts on #3813 |

Second batch: a `spec.nodeName` selector and `fawkes` in the `drop` rule, with its unit tests.

| AC | How |
| --- | --- |
| AC4, AC5 | `tests/unit/test_otel_collector_config.py`, seen to fail before the edit |
| Effect | After sync: `count({job="kubernetes-pods"})` reaches 0 on AKS, and the `smart-alerting`, `space-metrics` and `dora-metrics` ServiceMonitor targets stay `up` |
