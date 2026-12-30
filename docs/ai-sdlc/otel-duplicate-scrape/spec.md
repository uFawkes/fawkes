# Spec: drop the collector's copy of staging and prod metrics

- AC1: the collector's `kubernetes-pods` job scrapes no pod in `staging` or `prod`.
- AC2: it still scrapes annotated pods in other namespaces.
- AC3: every annotated pod in `staging` and `prod` stays scraped through its ServiceMonitor.

Decision (owner, 2026-12-29): drop the two namespaces rather than the whole job, so an annotated
pod elsewhere without a ServiceMonitor is not lost. The owner approved this `Application` edit.

## Fan-out (2026-12-30)

- AC4: each agent scrapes only pods on its own node, so a pod is collected at most once.
- AC5: the job also leaves out `fawkes`, whose annotated pods all have ServiceMonitors on both clusters.

Decision (owner, 2026-12-30): fix the collector duplicates.
