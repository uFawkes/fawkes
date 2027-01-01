#!/usr/bin/env python3
"""Send one deploy event the way a pipeline Fawkes doesn't run would, and check it reaches Prometheus (#3179).

The event is a CDEvents service.deployed, sent as an OTLP/HTTP metric data point: a monotonic sum with a delta of 1
and the event's fields as attributes. The collector's deltatocumulative processor turns it into the counter
cdevents_service_deployed_total. The sender never sets host.name: each collector pod labels its own counter with it.
The environment travels as deployment.environment.name, because the collector overwrites `environment` on every metric.

With --first-commit-at, the same request carries the change's lead time (first commit to now) as a gauge, which
arrives as cdevents_change_lead_time_seconds. Prometheus gets one sample per deploy for each series.

A check run must not look like a real deploy, so production is refused as the environment.

Usage: send-deploy-event.py --service S --environment E --endpoint URL [--first-commit-at UNIX_SECONDS]
       [--prometheus URL] [--print]
"""

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request

METRIC = "cdevents.service.deployed"
LEAD_TIME = "cdevents.change.lead_time"
COUNTER = "cdevents_service_deployed_total"
DELTA = 1


def _attrs(values: dict[str, str]) -> list[dict]:
    return [{"key": k, "value": {"stringValue": v}} for k, v in values.items()]


def body(service: str, environment: str, outcome: str, now_ns: int, lead_time_seconds: float | None = None) -> dict:
    target = {"service": service, "deployment.environment.name": environment}
    point = {
        "startTimeUnixNano": str(now_ns - 1_000_000_000),
        "timeUnixNano": str(now_ns),
        "asInt": "1",
        "attributes": _attrs({**target, "outcome": outcome}),
    }
    deployed = {"aggregationTemporality": DELTA, "isMonotonic": True, "dataPoints": [point]}
    metrics: list[dict] = [{"name": METRIC, "sum": deployed}]
    if lead_time_seconds is not None:
        sample = {"timeUnixNano": str(now_ns), "asDouble": lead_time_seconds, "attributes": _attrs(target)}
        metrics.append({"name": LEAD_TIME, "unit": "s", "gauge": {"dataPoints": [sample]}})
    return {
        "resourceMetrics": [
            {
                "resource": {"attributes": _attrs({"service.name": "cdevents-sender"})},
                "scopeMetrics": [{"scope": {"name": "fawkes.send-deploy-event"}, "metrics": metrics}],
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


def found(prometheus: str, query: str) -> bool:
    url = prometheus.rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": query})
    with urllib.request.urlopen(url, timeout=10) as response:
        return bool(json.load(response)["data"]["result"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--service", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--outcome", default="success")
    parser.add_argument("--endpoint", required=True, help="the collector's OTLP/HTTP base URL")
    parser.add_argument("--first-commit-at", type=int, help="Unix time of the change's first commit, for its lead time")
    parser.add_argument("--prometheus", help="Prometheus base URL; if set, wait for the counter there")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--interval", type=float, default=10)
    parser.add_argument("--print", action="store_true", help="print the OTLP body and send nothing")
    args = parser.parse_args(argv)
    if args.environment in {"production", "prod"}:
        parser.error("a check must not count as a production deploy")

    now_ns = time.time_ns()
    lead_time = None
    if args.first_commit_at is not None:
        lead_time = now_ns / 1e9 - args.first_commit_at
        if lead_time < 0:
            parser.error("--first-commit-at is in the future")

    payload = body(args.service, args.environment, args.outcome, now_ns, lead_time)
    if args.print:
        print(json.dumps(payload, indent=2))
        return 0
    send(args.endpoint, payload)
    print(f"sent {METRIC} for {args.service} in {args.environment}")
    if not args.prometheus:
        return 0

    query = f'{COUNTER}{{service="{args.service}",deployment_environment_name="{args.environment}"}}'
    deadline = time.monotonic() + args.timeout
    while True:
        if found(args.prometheus, query):
            print(f"{COUNTER} for {args.service} reached Prometheus")
            return 0
        if time.monotonic() >= deadline:
            print(f"{query} not in Prometheus after {args.timeout:g}s", file=sys.stderr)
            return 1
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
