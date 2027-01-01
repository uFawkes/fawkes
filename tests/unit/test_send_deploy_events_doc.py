"""The script in docs/how-to/observability/send-deploy-events.md sends what the DORA rules read (#3179, AC-CP-03).

The guide's own bash block runs here against a fake collector, and its body is compared with the one from
scripts/send-deploy-event.py, which was checked against a real collector and Prometheus.
"""

import importlib.util
import json
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/how-to/observability/send-deploy-events.md"
SPEC = importlib.util.spec_from_file_location("send_deploy_event", ROOT / "scripts" / "send-deploy-event.py")
assert SPEC is not None and SPEC.loader is not None
sde = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sde)


@pytest.fixture
def collector() -> Iterator[tuple[str, list[tuple[str, str, dict]]]]:
    received: list[tuple[str, str, dict]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers["Authorization"], body))
            self.send_response(200 if self.headers["Authorization"] == "Bearer good" else 401)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()


def run_the_guide(url: str, token: str, outcome: str = "success") -> int:
    (script,) = re.findall(r"```bash\n(.*?)```", DOC.read_text(), re.DOTALL)
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "FAWKES_EVENTS_URL": url,
        "FAWKES_EVENTS_TOKEN": token,
        "SERVICE": "svc",
        "OUTCOME": outcome,
        "FIRST_COMMIT_AT": str(int(time.time()) - 7200),
    }
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, check=False).returncode


def _shape(body: dict) -> dict:
    """The body with its times and sender name blanked, so the guide's and the script's can be compared."""
    text = re.sub(r'"(startTimeUnixNano|timeUnixNano)": "\d+"', r'"\1": "T"', json.dumps(body, sort_keys=True))
    text = re.sub(r'"asDouble": [\d.]+', '"asDouble": 0', text)
    out = json.loads(text)
    out["resourceMetrics"][0]["scopeMetrics"][0].pop("scope", None)
    out["resourceMetrics"][0].pop("resource", None)
    return out


@pytest.mark.parametrize("outcome", ["success", "failure"])
def test_the_guide_sends_the_event_the_rules_read(collector, outcome: str) -> None:
    url, received = collector
    assert run_the_guide(url, "good", outcome) == 0
    ((path, auth, body),) = received
    assert (path, auth) == ("/v1/metrics", "Bearer good")
    lead_time = 7200.0
    assert _shape(body) == _shape(sde.body("svc", "production", outcome, time.time_ns(), lead_time))
    gauge = body["resourceMetrics"][0]["scopeMetrics"][0]["metrics"][1]["gauge"]["dataPoints"][0]
    assert abs(gauge["asDouble"] - lead_time) < 60
    assert abs(int(gauge["timeUnixNano"]) / 1e9 - time.time()) < 60


def test_a_rejected_event_fails_the_step(collector) -> None:
    assert run_the_guide(collector[0], "wrong") != 0
