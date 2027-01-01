"""The nightly canary reports its own sync and run time, so the dora:* rules can subtract them (#3057, task 1).

scripts/send-canary-metrics.py sends fawkes_canary_argocd_syncs_total{name,phase} and
fawkes_canary_pipelinerun_duration_seconds_bucket{status,pipeline,le} as OTLP/HTTP deltas. The collector's
deltatocumulative processor keeps the counts and prometheusremotewrite names them. The subtraction in
platform/apps/prometheus/rules/dora.yml only matches when the names, labels and buckets equal the real series'.
Here the script runs against a fake collector.
"""

import importlib.util
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("send_canary_metrics", ROOT / "scripts" / "send-canary-metrics.py")
assert SPEC is not None and SPEC.loader is not None
scm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scm)

RULES = (ROOT / "platform" / "apps" / "prometheus" / "rules" / "dora.yml").read_text()
# tekton_pipelines_controller_pipelinerun_duration_seconds in Tekton v1.18.0
# (pkg/pipelinerunmetrics/metrics.go, WithExplicitBucketBoundaries), the version in platform/apps/tekton/upstream/.
TEKTON_BOUNDS = [10, 30, 60, 300, 900, 1800, 3600, 5400, 10800, 21600, 43200, 86400]
ARGS = ["--app", "python-fawkes-path-staging", "--pipeline", "python-fawkes-path-pipeline", "--duration", "420"]


def attrs(items: list[dict]) -> dict:
    return {a["key"]: a["value"]["stringValue"] for a in items}


def prometheus_name(metric: dict) -> str:
    """The name prometheusremotewrite gives an OTLP metric, with its default suffixes."""
    name = metric["name"].replace(".", "_")
    if metric.get("unit") == "s":
        name += "_seconds"
    if "sum" in metric and metric["sum"]["isMonotonic"]:
        return name + "_total"
    if "histogram" in metric:
        return name + "_bucket"
    return name


def metrics(body: dict) -> dict[str, dict]:
    (resource,) = body["resourceMetrics"]
    assert "host.name" not in json.dumps(resource)
    (scope,) = resource["scopeMetrics"]
    return {prometheus_name(m): m for m in scope["metrics"]}


def test_the_names_are_the_ones_the_rules_subtract() -> None:
    body = scm.body("python-fawkes-path-staging", "Succeeded", "python-fawkes-path-pipeline", "success", 420, 2_000)
    names = set(metrics(body))
    assert names == {"fawkes_canary_argocd_syncs_total", "fawkes_canary_pipelinerun_duration_seconds_bucket"}
    for name in names:
        assert f"over_time({name}" in RULES, name


def test_the_sync_is_one_delta_labelled_like_argo_cds_counter() -> None:
    body = scm.body("python-fawkes-path-staging", "Succeeded", "python-fawkes-path-pipeline", "success", 420, 2_000)
    sync = metrics(body)["fawkes_canary_argocd_syncs_total"]["sum"]
    assert sync["aggregationTemporality"] == 1  # delta
    (point,) = sync["dataPoints"]
    assert point["asInt"] == "1"
    assert int(point["startTimeUnixNano"]) < int(point["timeUnixNano"]) == 2_000
    # dora:argocd_syncs:increase30d subtracts on (name, phase).
    assert "on (name, phase)" in RULES
    assert attrs(point["attributes"]) == {"name": "python-fawkes-path-staging", "phase": "Succeeded"}


def test_the_run_time_is_one_delta_in_tektons_buckets() -> None:
    body = scm.body("python-fawkes-path-staging", "Succeeded", "python-fawkes-path-pipeline", "success", 420, 2_000)
    histogram = metrics(body)["fawkes_canary_pipelinerun_duration_seconds_bucket"]["histogram"]
    assert histogram["aggregationTemporality"] == 1
    (point,) = histogram["dataPoints"]
    # dora:pipelinerun_duration_bucket:increase30d subtracts on (le, pipeline), and reads status="success" only.
    assert "on (le, pipeline)" in RULES
    assert attrs(point["attributes"]) == {"status": "success", "pipeline": "python-fawkes-path-pipeline"}
    assert point["explicitBounds"] == TEKTON_BOUNDS
    assert point["count"] == "1"
    assert point["sum"] == 420
    # 420 s falls in (300, 900]: one count there, none elsewhere, +Inf last.
    counts = [int(c) for c in point["bucketCounts"]]
    assert len(counts) == len(TEKTON_BOUNDS) + 1
    assert counts[TEKTON_BOUNDS.index(900)] == 1
    assert sum(counts) == 1


@pytest.mark.parametrize(("seconds", "bucket"), [(10, 0), (10.5, 1), (86400, 11), (90000, 12)])
def test_a_duration_lands_in_the_bucket_prometheus_would_count_it(seconds: float, bucket: int) -> None:
    body = scm.body("python-fawkes-path-staging", "Succeeded", "python-fawkes-path-pipeline", "success", seconds, 2_000)
    (point,) = metrics(body)["fawkes_canary_pipelinerun_duration_seconds_bucket"]["histogram"]["dataPoints"]
    assert [int(c) for c in point["bucketCounts"]].index(1) == bucket


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--app", "python-fawkes-path"),  # the bare service: Argo CD has no such app since #3115
        ("--pipeline", "python-fawkes-path"),
        ("--duration", "-1"),
    ],
)
def test_refuses_names_and_values_the_rules_would_never_match(flag: str, value: str) -> None:
    args = list(ARGS)
    args[args.index(flag) + 1] = value
    with pytest.raises(SystemExit) as exit_info:
        scm.main([*args, "--endpoint", "http://x", "--print"])
    assert exit_info.value.code == 2


@pytest.fixture
def collector():
    posts: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_POST(self) -> None:
            assert self.path == "/v1/metrics"
            assert self.headers["Content-Type"] == "application/json"
            posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", posts
    server.shutdown()


def test_sends_both_series_in_one_request(collector, capsys) -> None:
    url, posts = collector
    assert scm.main([*ARGS, "--endpoint", url]) == 0
    (post,) = posts
    assert set(metrics(post)) == {
        "fawkes_canary_argocd_syncs_total",
        "fawkes_canary_pipelinerun_duration_seconds_bucket",
    }
    assert re.search(r"python-fawkes-path-staging", capsys.readouterr().out)
