# Plan: stop Prometheus being killed by its liveness probe

Traces to the acceptance goal paruff/fawkes#2636. On `fawkes-dev-aks` the
Prometheus pod was 1/2 Ready with 36 restarts: at its 500m CPU limit it missed
the 3s liveness probe during WAL replay and was killed before head compaction
finished, so the WAL kept growing.

## Verification Strategy

- Red first (observed): `kubectl get pod -n monitoring prometheus-prometheus-prometheus-0`
  shows 1/2 and a rising restart count; events show liveness timeouts.
- Green after ArgoCD syncs the merged change: the pod is 2/2, restarts stop
  climbing, and `make validate-plane-observability` plus the AT-E1-012
  component health check report Prometheus ready.
- Requests are unchanged; only limits rise (see the dated entries below), so scheduling
  on the small dev node pool is unaffected.
- 28 Dec 2026 (#3813, owner approved): the pod was back at 1/2 with 147 restarts, this time OOM-killed (exit 137) at
  the 2Gi limit within minutes of each start. The memory limit goes to 4Gi; requests stay the same
  (`tests/unit/test_prometheus_memory_limit.py`). What made memory grow is not known: Prometheus did not stay up long
  enough to ask. After the sync, check that the pod is 2/2 for an hour and read its peak memory.
- 30 Dec 2026 (#3813, owner approved): the head held 892k series back to 28 Dec, one 2h block took 50 minutes to write
  and memory sat at 3.85 of 4Gi. The limit goes to 7Gi until the backlog is compacted, then comes down again; requests
  stay the same (`tests/unit/test_prometheus_memory_limit.py`). That memory stalls compaction is an inference. After the
  sync: the head spans a few hours, the WAL shrinks, no new OOM kills, and volume use stops rising (18.5 of 21GB).
- 30 Dec 2026, later (#3813): with 7Gi the backlog compacted within 5 minutes of the restart (head 247k series, WAL
  4GB, volume 8.4GB, working set 1.75Gi after a 4.04Gi peak). The limit returns to 4Gi, so no cluster that syncs this
  Application keeps the 7Gi ceiling, and the memory request goes from 512Mi to 2Gi. Checked that it fits: AKS node
  requests were 23% of 14.5Gi; k3s-lan's nodes had requested 72% and 58%. After the sync: 2/2, no OOM kills for a day.
