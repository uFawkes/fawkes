# Plan: the per-node collector runs on Spot nodes (#2511)

AKS puts the taint `kubernetes.azure.com/scalesetpriority=spot:NoSchedule` on every Spot node. The collector
DaemonSet doesn't tolerate it, so a node in the optional Spot pool (#2506) would send no logs or telemetry.
The fix is one toleration in the Helm values of `platform/apps/opentelemetry/otel-collector-application.yaml`.

The Spot pool is still off (`spot_node_pool_max_count` is 0). This has to land before it is turned on (#3507).

## Other per-node agents

| Agent | Tolerates Spot? |
| --- | --- |
| node-exporter | Yes. On `fawkes-dev-aks` on 2026-12-26 it tolerates every `NoSchedule` taint |
| chaos-daemon | No. It isn't running on `fawkes-dev-aks`, so it is left alone. Without it, Chaos Mesh can't inject network faults into pods on a Spot node |

## Verification Strategy

- Red first: `tests/unit/test_otel_agent_spot_toleration.py` fails on `main` and passes with the toleration.
- `helm template` with chart 0.182.0, before and after: the only difference is the toleration.
- After merge, Argo CD rolls the collector DaemonSet once on each cluster. Check that it is Synced and Healthy.
- **Needs a Spot node, so #2511 stays open until then:** the agent is `Ready` on that node and its logs reach Loki.
