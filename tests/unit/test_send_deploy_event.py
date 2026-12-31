"""A deploy event from a pipeline Fawkes doesn't run reaches Prometheus (#3179, task 2).

scripts/send-deploy-event.py sends one CDEvents service.deployed as an OTLP/HTTP metric data point (a delta of 1),
then waits for the counter to appear in Prometheus. Here it runs against a fake collector and a fake Prometheus.
"""

import importlib.util
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("send_deploy_event", ROOT / "scripts" / "send-deploy-event.py")
assert SPEC is not None and SPEC.loader is not None
sde = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sde)


def metrics(body: dict) -> list[dict]:
    return body["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]


def attrs(items: list[dict]) -> dict:
    return {a["key"]: a["value"]["stringValue"] for a in items}


def test_the_body_is_one_delta_of_one_with_the_event_fields() -> None:
    body = sde.body("cdevents-check", "test", "success", now_ns=2_000_000_000)
    resource = body["resourceMetrics"][0]["resource"]
    assert attrs(resource["attributes"]) == {"service.name": "cdevents-sender"}
    metric = body["resourceMetrics"][0]["scopeMetrics"][0]["metrics"][0]
    assert metric["name"] == "cdevents.service.deployed"
    assert metric["sum"]["aggregationTemporality"] == 1  # delta
    assert metric["sum"]["isMonotonic"] is True
    (point,) = metric["sum"]["dataPoints"]
    assert point["asInt"] == "1"
    assert int(point["startTimeUnixNano"]) < int(point["timeUnixNano"]) == 2_000_000_000
    assert attrs(point["attributes"]) == {
        "service": "cdevents-check",
        "deployment.environment.name": "test",
        "outcome": "success",
    }


def test_the_environment_does_not_use_a_name_the_collector_overwrites() -> None:
    # The collector's transform sets these resource attributes on every metric, and the exporter lets a resource
    # attribute win: `environment="test"` reached Prometheus as "development" on k3s-lan (2026-12-31).
    app = yaml.safe_load((ROOT / "platform/apps/opentelemetry/otel-collector-application.yaml").read_text())
    config = yaml.safe_load(app["spec"]["source"]["helm"]["values"])["config"]
    statements = [s for group in config["processors"]["transform"]["metric_statements"] for s in group["statements"]]
    overwritten = {key for s in statements for key in re.findall(r'set\(attributes\["([^"]+)"\]', s)}
    assert "environment" in overwritten
    for metric in metrics(sde.body("a", "test", "success", now_ns=2, lead_time_seconds=1.0)):
        (point,) = (metric.get("sum") or metric["gauge"])["dataPoints"]
        assert not overwritten & set(attrs(point["attributes"])), metric["name"]


def test_the_lead_time_is_a_gauge_beside_the_deploy() -> None:
    deployed, lead_time = metrics(sde.body("svc", "test", "success", now_ns=5, lead_time_seconds=7200.0))
    assert deployed["name"] == "cdevents.service.deployed"
    assert (lead_time["name"], lead_time["unit"]) == ("cdevents.change.lead_time", "s")
    (point,) = lead_time["gauge"]["dataPoints"]
    assert (point["asDouble"], point["timeUnixNano"]) == (7200.0, "5")
    assert attrs(point["attributes"]) == {"service": "svc", "deployment.environment.name": "test"}


def test_lead_time_runs_from_the_first_commit_to_now(capsys, monkeypatch) -> None:
    monkeypatch.setattr(sde.time, "time_ns", lambda: 10_000 * 10**9)
    args = ["--service", "a", "--environment", "test", "--endpoint", "http://x", "--print"]
    assert sde.main([*args, "--first-commit-at", "6400"]) == 0
    _, lead_time = metrics(json.loads(capsys.readouterr().out))
    assert lead_time["gauge"]["dataPoints"][0]["asDouble"] == 3600


def test_refuses_a_first_commit_in_the_future(capsys) -> None:
    args = ["--service", "a", "--environment", "test", "--endpoint", "http://x", "--print"]
    with pytest.raises(SystemExit) as exit_info:
        sde.main([*args, "--first-commit-at", "99999999999"])
    assert exit_info.value.code == 2
    assert "in the future" in capsys.readouterr().err


def test_the_sender_never_names_a_host() -> None:
    # Each collector pod labels its own counter with its host.name; a sender's would merge two pods' counters.
    assert "host.name" not in json.dumps(sde.body("a", "test", "success", now_ns=1))


@pytest.mark.parametrize("environment", ["production", "prod"])
def test_refuses_to_count_a_check_as_a_production_deploy(environment: str) -> None:
    with pytest.raises(SystemExit) as exit_info:
        sde.main(["--service", "cdevents-check", "--environment", environment, "--endpoint", "http://x", "--print"])
    assert exit_info.value.code == 2


class Fakes:
    def __init__(self, appears_after: int) -> None:
        self.posts: list[dict] = []
        self.queries: list[str] = []
        self.appears_after = appears_after


@pytest.fixture
def fakes():
    state = Fakes(appears_after=2)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_POST(self) -> None:
            assert self.path == "/v1/metrics"
            assert self.headers["Content-Type"] == "application/json"
            state.posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def do_GET(self) -> None:
            url = urlparse(self.path)
            assert url.path == "/api/v1/query"
            state.queries.append(parse_qs(url.query)["query"][0])
            found = len(state.queries) >= state.appears_after
            result = [{"metric": {}, "value": [0, "1"]}] if found else []
            payload = json.dumps({"status": "success", "data": {"resultType": "vector", "result": result}})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(payload.encode())

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()


def test_sends_once_then_waits_for_the_counter(fakes, capsys) -> None:
    code = sde.main(
        [
            "--service",
            "cdevents-check",
            "--environment",
            "test",
            "--endpoint",
            fakes.url,
            "--prometheus",
            fakes.url,
            "--timeout",
            "5",
            "--interval",
            "0.01",
        ]
    )
    assert code == 0
    assert len(fakes.posts) == 1
    assert (
        fakes.queries[-1]
        == 'cdevents_service_deployed_total{service="cdevents-check",deployment_environment_name="test"}'
    )
    assert "reached Prometheus" in capsys.readouterr().out


def test_fails_when_the_counter_never_appears(fakes, capsys) -> None:
    fakes.appears_after = 10_000
    code = sde.main(
        [
            "--service",
            "cdevents-check",
            "--environment",
            "test",
            "--endpoint",
            fakes.url,
            "--prometheus",
            fakes.url,
            "--timeout",
            "0.2",
            "--interval",
            "0.01",
        ]
    )
    assert code == 1
    assert "not in Prometheus" in capsys.readouterr().err
