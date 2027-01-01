"""Publishing a golden-path service's change lead time (#3671)."""

from __future__ import annotations

import io
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
from app import main, service_lead_time
from app.lead_time import Change, ProdSync

NOW = datetime(2026, 12, 29, tzinfo=UTC)


def _inputs(*first_commit_days_ago: int, synced_days_ago: int = 1):
    """One change per age, all deployed by one sync."""
    changes = [
        Change(str(i), f"{i:07d}" + "a" * 33, NOW - timedelta(days=d)) for i, d in enumerate(first_commit_days_ago)
    ]
    shas = [c.merge_sha for c in changes]
    return shas, changes, [ProdSync(shas[-1][:7], NOW - timedelta(days=synced_days_ago))]


def test_the_value_is_the_median_so_one_old_change_does_not_swamp_it() -> None:
    measured = service_lead_time.summarise(*_inputs(2, 3, 95), now=NOW)
    assert (measured.median_hours, measured.changes, measured.waiting) == (48.0, 3, 0)


def test_only_changes_deployed_in_the_window_count() -> None:
    measured = service_lead_time.summarise(*_inputs(60, synced_days_ago=40), now=NOW)
    assert (measured.median_hours, measured.changes) == (None, 0)


def test_no_measurement_publishes_no_value_rather_than_zero() -> None:
    text = "\n".join(service_lead_time.render({"svc": service_lead_time.Measured(None, 0, 2)}, {}))
    assert "fawkes_service_change_lead_time_hours{" not in text
    assert 'fawkes_service_changes_waiting{service="svc"} 2' in text


def test_before_the_first_read_only_the_failure_count_is_published() -> None:
    lines = service_lead_time.render({"svc": None}, {"svc": 3})
    assert [line for line in lines if not line.startswith("#")] == [
        'fawkes_service_lead_time_refresh_failures_total{service="svc"} 3'
    ]


def _token(tmp_path: Path) -> Path:
    (tmp_path / "token").write_text("t0ken\n")
    return tmp_path


def test_the_application_is_read_with_the_pods_token(tmp_path) -> None:
    seen = []

    def open_(request, **kwargs):
        seen.append((request.full_url, request.get_header("Authorization")))
        return io.BytesIO(b'{"status": {}}')

    with patch("app.service_lead_time.urlopen", side_effect=open_), patch("ssl.create_default_context"):
        assert service_lead_time.read_application("svc-prod", _token(tmp_path)) == {"status": {}}
    assert seen == [
        (
            "https://kubernetes.default.svc/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/svc-prod",
            "Bearer t0ken",
        )
    ]


def test_a_refused_read_is_raised_with_context(tmp_path) -> None:
    refused = HTTPError("u", 403, "Forbidden", {}, None)
    with patch("app.service_lead_time.urlopen", side_effect=refused), patch("ssl.create_default_context"):
        with pytest.raises(RuntimeError, match="svc-prod.*403"):
            service_lead_time.read_application("svc-prod", _token(tmp_path))


def test_a_failed_gitops_read_is_raised_with_context() -> None:
    failed = subprocess.CalledProcessError(1, "gh", stderr="HTTP 404: Not Found")
    with patch("app.collectors.github.subprocess.run", side_effect=failed):
        with pytest.raises(RuntimeError, match="base/deployment.yaml.*404"):
            service_lead_time.read_gitops_file("o/r", "abc", "base/deployment.yaml")


def test_every_service_is_published_under_one_header_per_series() -> None:
    lines = service_lead_time.render(
        {"a": service_lead_time.Measured(5.0, 1, 0), "b": service_lead_time.Measured(3.0, 2, 1)}, {"b": 4}
    )
    for sample in (
        'fawkes_service_change_lead_time_hours{service="a"} 5.0',
        'fawkes_service_change_lead_time_hours{service="b"} 3.0',
        'fawkes_service_lead_time_refresh_failures_total{service="a"} 0',
        'fawkes_service_lead_time_refresh_failures_total{service="b"} 4',
    ):
        assert sample in lines
    headers = [line for line in lines if line.startswith("#")]
    assert len(headers) == len(set(headers))  # Prometheus takes one HELP and one TYPE per series name


def test_measure_reads_the_named_services_own_repos_and_application() -> None:
    first, second = "a" * 40, "b" * 40
    changes = [Change("2", second, datetime(2026, 12, 31, 14, 36, 58, tzinfo=UTC))]
    history = [
        {"revision": "r0", "deployedAt": "2026-12-31T12:29:13Z"},
        {"revision": "r1", "deployedAt": "2026-12-31T17:40:04Z"},
    ]
    tags = {"r0": first[:7], "r1": second[:7]}

    def pin(repo: str, revision: str, path: str) -> str:
        assert repo == "uFawkes/invoices-fawkes-path-gitops"
        return f"images: [{{name: ghcr.io/paruff/invoices-fawkes-path, newTag: {tags[revision]}}}]"

    with (
        patch("app.service_lead_time.GitHubCollector") as github,
        patch("app.service_lead_time.read_application", return_value={"status": {"history": history}}) as read,
        patch("app.service_lead_time.read_gitops_file", side_effect=pin),
        patch("app.service_lead_time.datetime") as clock,
    ):
        clock.now.return_value = datetime(2027, 1, 1, tzinfo=UTC)
        github.return_value.read_lead_time_inputs.return_value = ([first, second], changes)
        measured = service_lead_time.measure("invoices-fawkes-path")
    github.return_value.read_lead_time_inputs.assert_called_once_with("uFawkes/invoices-fawkes-path")
    read.assert_called_once_with("invoices-fawkes-path-prod")
    assert measured.changes == 1
    assert measured.median_hours == pytest.approx(3.0517, abs=0.001)


def test_one_services_failed_refresh_keeps_its_last_value_and_does_not_stop_the_others(monkeypatch) -> None:
    old, new = service_lead_time.Measured(5.0, 1, 0), service_lead_time.Measured(3.0, 1, 0)
    monkeypatch.setattr(main, "LEAD_TIME_SERVICES", ("broken", "fine"))
    monkeypatch.setattr(main, "_service_lead_times", {"broken": old})
    monkeypatch.setattr(main, "_service_lead_time_failures", {})

    def measure(service: str) -> service_lead_time.Measured:
        if service == "broken":
            raise RuntimeError("boom")
        return new

    with patch("app.service_lead_time.measure", side_effect=measure):
        main._refresh_service_lead_times()
    assert main._service_lead_times == {"broken": old, "fine": new}
    assert main._service_lead_time_failures == {"broken": 1}


def test_the_measured_services() -> None:
    assert main.LEAD_TIME_SERVICES == ("python-fawkes-path", "invoices-fawkes-path")
