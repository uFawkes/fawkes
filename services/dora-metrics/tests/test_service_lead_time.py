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
    text = "\n".join(service_lead_time.render("svc", service_lead_time.Measured(None, 0, 2), failures=0))
    assert "fawkes_service_change_lead_time_hours{" not in text
    assert 'fawkes_service_changes_waiting{service="svc"} 2' in text


def test_before_the_first_read_only_the_failure_count_is_published() -> None:
    lines = service_lead_time.render("svc", None, failures=3)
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


def test_a_failed_refresh_keeps_the_last_value_and_counts_the_failure(monkeypatch) -> None:
    measured = service_lead_time.Measured(5.0, 1, 0)
    monkeypatch.setattr(main, "_service_lead_time", measured)
    monkeypatch.setattr(main, "_service_lead_time_failures", 0)
    with patch("app.service_lead_time.measure", side_effect=RuntimeError("boom")):
        main._refresh_service_lead_time()
    assert (main._service_lead_time, main._service_lead_time_failures) == (measured, 1)
