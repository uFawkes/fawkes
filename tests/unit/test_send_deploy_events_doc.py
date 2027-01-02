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


def _serve(answers: list[int], delay: float = 0) -> tuple[HTTPServer, list[tuple[str, str, dict]]]:
    """A fake collector that answers each POST with the next status in answers (the last one repeats)."""
    received: list[tuple[str, str, dict]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers["Authorization"], body))
            time.sleep(delay)
            status = answers[min(len(received), len(answers)) - 1]
            if status == 200 and self.headers["Authorization"] != "Bearer good":
                status = 401
            self.send_response(status)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, received


@pytest.fixture
def collector() -> Iterator[tuple[str, list[tuple[str, str, dict]]]]:
    server, received = _serve([200])
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()


def run_the_guide(url: str, token: str, outcome: str = "success") -> int:
    return _run(url, token, outcome).returncode


def _run(url: str, token: str, outcome: str = "success") -> subprocess.CompletedProcess[bytes]:
    (script,) = re.findall(r"```bash\n(.*?)```", DOC.read_text(), re.DOTALL)
    # The guide waits between tries and allows 10 seconds per try; the tests don't wait.
    script = re.sub(r"sleep \$\(\(.*?\)\)", "true", script).replace("--max-time 10", "--max-time 1")
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "FAWKES_EVENTS_URL": url,
        "FAWKES_EVENTS_TOKEN": token,
        "SERVICE": "svc",
        "OUTCOME": outcome,
        "FIRST_COMMIT_AT": str(int(time.time()) - 7200),
    }
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, check=False)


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


# Retries (#4064, owner's answer of 2 January 2027): retry only when the event surely didn't arrive, because the rules
# count samples and a retry that lands on another collector pod would count one deploy twice.


def test_a_503_is_retried_with_the_same_event() -> None:
    server, received = _serve([503, 503, 200])
    try:
        assert _run(f"http://127.0.0.1:{server.server_port}", "good").returncode == 0
    finally:
        server.shutdown()
    assert len(received) == 3
    assert received[0][2] == received[1][2] == received[2][2]


def test_a_503_every_time_gives_up_after_three_tries() -> None:
    server, received = _serve([503])
    try:
        assert _run(f"http://127.0.0.1:{server.server_port}", "good").returncode != 0
    finally:
        server.shutdown()
    assert len(received) == 3


@pytest.mark.parametrize("status", [400, 401, 500, 502, 504])
def test_other_errors_are_not_retried(status: int) -> None:
    server, received = _serve([status])
    try:
        assert _run(f"http://127.0.0.1:{server.server_port}", "good").returncode != 0
    finally:
        server.shutdown()
    assert len(received) == 1


def test_a_timeout_is_not_retried() -> None:
    server, received = _serve([200], delay=2)
    try:
        assert _run(f"http://127.0.0.1:{server.server_port}", "good").returncode != 0
    finally:
        server.shutdown()
    assert len(received) == 1


def test_a_refused_connection_is_retried_then_fails() -> None:
    server, _ = _serve([200])
    port = server.server_port
    server.shutdown()
    server.server_close()
    result = _run(f"http://127.0.0.1:{port}", "good")
    assert result.returncode != 0
    assert result.stderr.decode().count("trying again") == 2


def test_the_guide_says_why_it_does_not_retry_everything() -> None:
    text = DOC.read_text()
    assert "twice" in text and "timeout" in text.lower()
