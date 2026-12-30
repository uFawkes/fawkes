"""tests/acceptance/member_journeys/journey_delivery.py: the marker push against a fake GitHub, and the wait."""

from __future__ import annotations

import base64
import importlib.util
import json
import subprocess
import sys
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1] / "acceptance" / "member_journeys" / "journey_delivery.py"
_spec = importlib.util.spec_from_file_location("journey_delivery", MODULE)
assert _spec is not None and _spec.loader is not None
journey_delivery = importlib.util.module_from_spec(_spec)
sys.modules["journey_delivery"] = journey_delivery
_spec.loader.exec_module(journey_delivery)

PATH = "/repos/paruff/journey-probe/contents/.journey/last-run.txt"


class FakeGitHub(BaseHTTPRequestHandler):
    existing: str | None = None
    puts: list[dict] = []
    put_error: tuple[int, dict] | None = None

    def log_message(self, *args: object) -> None:
        pass

    def _json(self, code: int, body: dict) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self) -> None:
        assert self.headers["Authorization"] == "Bearer t"
        if self.path == PATH and FakeGitHub.existing:
            self._json(200, {"sha": FakeGitHub.existing})
        else:
            self._json(404, {"message": "Not Found"})

    def do_PUT(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGitHub.puts.append(body)
        if FakeGitHub.put_error:
            self._json(*FakeGitHub.put_error)
            return
        self._json(201, {"commit": {"sha": "abc1234def"}})


@pytest.fixture
def api():
    FakeGitHub.puts = []
    FakeGitHub.put_error = None
    server = HTTPServer(("127.0.0.1", 0), FakeGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


WHEN = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


def test_the_first_run_creates_the_marker_and_returns_the_commit(api: str) -> None:
    FakeGitHub.existing = None
    sha = journey_delivery.push_marker("paruff/journey-probe", "t", api=api, now=WHEN)
    assert sha == "abc1234def"
    (put,) = FakeGitHub.puts
    assert "sha" not in put
    assert base64.b64decode(put["content"]).decode() == "2026-12-21T03:00:00Z\n"
    assert put["message"] == "chore(journey): nightly member journey run 2026-12-21T03:00:00Z"


def test_a_later_run_updates_the_marker_in_place(api: str) -> None:
    FakeGitHub.existing = "blob123"
    journey_delivery.push_marker("paruff/journey-probe", "t", api=api, now=WHEN)
    assert FakeGitHub.puts[0]["sha"] == "blob123"


def test_a_refused_marker_commit_reports_github_s_reason(api: str) -> None:
    """The nightly log should say why GitHub refused the commit, not only its status (#3900)."""
    FakeGitHub.existing = "blob123"
    FakeGitHub.put_error = (409, {"message": "Repository rule violations found", "status": "409"})
    with pytest.raises(journey_delivery.requests.HTTPError) as refused:
        journey_delivery.push_marker("paruff/journey-probe", "t", api=api, now=WHEN)
    assert "409" in str(refused.value)
    assert "Repository rule violations found" in str(refused.value)
    assert "Bearer" not in str(refused.value)


def test_wait_for_stops_as_soon_as_the_check_passes() -> None:
    answers = iter([False, False, True])
    naps: list[float] = []
    assert journey_delivery.wait_for(lambda: next(answers), timeout=600, interval=60, sleep=naps.append)
    assert naps == [60, 60]


def test_wait_for_gives_up_at_the_timeout() -> None:
    naps: list[float] = []
    assert not journey_delivery.wait_for(lambda: False, timeout=0, interval=60, sleep=naps.append)
    assert naps == []


def _plane(monkeypatch: pytest.MonkeyPatch, *codes: int) -> list[tuple[str, str, str]]:
    """run_plane answers with these exit codes in turn; returns the calls it got."""
    answers = iter(codes)
    calls: list[tuple[str, str, str]] = []

    def run(plane: str, service: str, sha: str) -> subprocess.CompletedProcess[str]:
        calls.append((plane, service, sha))
        code = next(answers)
        return subprocess.CompletedProcess([], code, stdout=f"stdout {code}\n", stderr="stderr\n")

    monkeypatch.setattr(journey_delivery, "run_plane", run)
    return calls


def test_a_plane_that_is_not_ready_yet_is_checked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _plane(monkeypatch, 1, 0)
    ok, _ = journey_delivery.wait_for_plane("security", "svc", "abc", timeout=600, interval=60, sleep=lambda _: None)
    assert ok
    assert calls == [("security", "svc", "abc")] * 2


def test_a_plane_that_never_passes_reports_what_its_last_check_said(monkeypatch: pytest.MonkeyPatch) -> None:
    _plane(monkeypatch, 1)
    ok, output = journey_delivery.wait_for_plane("security", "svc", "abc", timeout=0, interval=60)
    assert not ok
    assert "stdout 1" in output and "stderr" in output


def test_the_merge_a_person_does_is_not_in_the_scenario_that_checks_the_promotion_pr() -> None:
    """It always skips, and a skip in that scenario reports the checked promotion PR as SKIPPED too (#3416)."""
    feature = (MODULE.parent / "self_serve_delivery.feature").read_text()
    scenarios = feature.split("Scenario: ")
    promotion = next(s for s in scenarios if s.startswith("Promotion to production"))
    assert "approver reviews it" in promotion
    assert "after an approver merges it" not in promotion
    assert "after an approver merges it" in feature
