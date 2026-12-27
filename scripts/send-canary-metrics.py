#!/usr/bin/env python3
"""Send the nightly canary's sync and run time, so the dora:* rules can subtract them (#3057, task 1).

Argo CD's and Tekton's own series cannot tell a canary from a real deploy, so the canary reports itself as
fawkes_canary_argocd_syncs_total{name,phase} and fawkes_canary_pipelinerun_duration_seconds_bucket{status,pipeline,le},
shaped like argocd_app_sync_total and Tekton's run-time histogram, and platform/apps/prometheus/rules/dora.yml
subtracts them on (name, phase) and on (le, pipeline). Both go in one OTLP/HTTP request as deltas of one sync and
one run; the collector's deltatocumulative processor keeps the counts and prometheusremotewrite adds the _total,
_seconds and _bucket suffixes. As in send-deploy-event.py, the sender never sets host.name.

name must be the real Argo CD app (<service>-staging or <service>-prod since #3115) and pipeline the real
Tekton pipeline, or the subtraction matches nothing.

Usage: send-canary-metrics.py --app APP --pipeline P --duration SECONDS --endpoint URL [--phase Succeeded] [--print]
"""

import argparse
import bisect
import json
import time
import urllib.request

DELTA = 1
# tekton_pipelines_controller_pipelinerun_duration_seconds in Tekton v1.18.0 (pkg/pipelinerunmetrics/metrics.go).
# The subtraction is on le, so these must stay equal to the running Tekton's buckets.
TEKTON_BOUNDS = [10, 30, 60, 300, 900, 1800, 3600, 5400, 10800, 21600, 43200, 86400]


def _attrs(values: dict[str, str]) -> list[dict]:
    return [{"key": k, "value": {"stringValue": v}} for k, v in values.items()]


def body(app: str, phase: str, pipeline: str, status: str, seconds: float, now_ns: int) -> dict:
    start = str(now_ns - 1_000_000_000)
    counts = [0] * (len(TEKTON_BOUNDS) + 1)
    counts[bisect.bisect_left(TEKTON_BOUNDS, seconds)] = 1  # OTLP bucket i holds (bound[i-1], bound[i]], as le does
    sync = {
        "name": "fawkes.canary.argocd.syncs",
        "sum": {
            "aggregationTemporality": DELTA,
            "isMonotonic": True,
            "dataPoints": [
                {
                    "startTimeUnixNano": start,
                    "timeUnixNano": str(now_ns),
                    "asInt": "1",
                    "attributes": _attrs({"name": app, "phase": phase}),
                }
            ],
        },
    }
    run = {
        "name": "fawkes.canary.pipelinerun.duration",
        "unit": "s",
        "histogram": {
            "aggregationTemporality": DELTA,
            "dataPoints": [
                {
                    "startTimeUnixNano": start,
                    "timeUnixNano": str(now_ns),
                    "count": "1",
                    "sum": seconds,
                    "bucketCounts": [str(c) for c in counts],
                    "explicitBounds": TEKTON_BOUNDS,
                    "attributes": _attrs({"status": status, "pipeline": pipeline}),
                }
            ],
        },
    }
    return {
        "resourceMetrics": [
            {
                "resource": {"attributes": _attrs({"service.name": "fawkes-canary-sender"})},
                "scopeMetrics": [{"scope": {"name": "fawkes.send-canary-metrics"}, "metrics": [sync, run]}],
            }
        ]
    }


def send(endpoint: str, payload: dict) -> None:
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/v1/metrics",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--app", required=True, help="the Argo CD app the canary synced, e.g. python-fawkes-path-staging"
    )
    parser.add_argument("--phase", default="Succeeded", choices=["Succeeded", "Failed", "Error"])
    parser.add_argument("--pipeline", required=True, help="the Tekton pipeline, e.g. python-fawkes-path-pipeline")
    parser.add_argument("--status", default="success", choices=["success", "failed", "cancelled"])
    parser.add_argument("--duration", required=True, type=float, help="the canary PipelineRun's duration in seconds")
    parser.add_argument("--endpoint", required=True, help="the collector's OTLP/HTTP base URL")
    parser.add_argument("--print", action="store_true", help="print the OTLP body and send nothing")
    args = parser.parse_args(argv)
    if not args.app.endswith(("-staging", "-prod")):
        parser.error("--app must be an Argo CD app, <service>-staging or <service>-prod (#3115)")
    if not args.pipeline.endswith("-pipeline"):
        parser.error("--pipeline must be the Tekton pipeline's name, <service>-pipeline")
    if args.duration < 0:
        parser.error("--duration must be 0 or more seconds")

    payload = body(args.app, args.phase, args.pipeline, args.status, args.duration, time.time_ns())
    if args.print:
        print(json.dumps(payload, indent=2))
        return 0
    send(args.endpoint, payload)
    print(f"sent the canary sync of {args.app} ({args.phase}) and {args.duration:g}s run of {args.pipeline}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
