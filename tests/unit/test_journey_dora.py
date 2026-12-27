"""tests/acceptance/member_journeys/dora.py: the provisioned DORA dashboard and the DORA plane call. No cluster."""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.parse
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "tests" / "acceptance" / "member_journeys" / "dora.py"
sys.path.insert(0, str(MODULE.parent))  # dora.py reuses journey_delivery's wait
_spec = importlib.util.spec_from_file_location("dora", MODULE)
assert _spec is not None and _spec.loader is not None
dora = importlib.util.module_from_spec(_spec)
sys.modules["dora"] = dora
_spec.loader.exec_module(dora)

CONFIGMAP = ROOT / "platform" / "apps" / "grafana-dashboards" / "dora-metrics-dashboard-configmap.yaml"


def _repo_configmap() -> dict:
    return next(d for d in yaml.safe_load_all(CONFIGMAP.read_text()) if d and d.get("kind") == "ConfigMap")


def _panel(title: str, expr: str, datasource: dict | None = None) -> dict:
    return {"title": title, "datasource": datasource, "targets": [{"expr": expr}]}


def test_the_configmap_in_the_repo_is_the_one_the_journey_reads() -> None:
    cm = _repo_configmap()
    namespace, name, _ = dora.CONFIGMAP
    assert (cm["metadata"]["namespace"], cm["metadata"]["name"]) == (namespace, name)


def test_the_repo_dashboard_shows_all_four_metrics_per_service() -> None:
    assert dora.missing_metrics(dora.dashboard_from_configmap(_repo_configmap())) == []


def test_the_repo_dashboard_draws_no_sample_data() -> None:
    assert dora.sample_data_panels(dora.dashboard_from_configmap(_repo_configmap())) == []


def test_a_missing_key_is_an_error_not_an_empty_dashboard() -> None:
    with pytest.raises(KeyError):
        dora.dashboard_from_configmap({"data": {}})


def test_a_metric_queried_only_across_services_counts_as_missing() -> None:
    dashboard = {
        "panels": [
            _panel("DF", 'dora:deployment_frequency:rate30d_by_app{name=~"$app"}'),
            _panel("LT", "dora:lead_time_hours:p50_30d_by_app"),
            {"title": "row", "panels": [_panel("CFR", 'dora:change_failure_rate:ratio30d_by_app{name=~"$app"}')]},
        ]
    }
    assert dora.missing_metrics(dashboard) == ["lead time", "time to restore"]


def test_a_testdata_panel_is_reported() -> None:
    dashboard = {"panels": [_panel("fake", "", {"type": "grafana-testdata-datasource"}), _panel("real", "x")]}
    assert dora.sample_data_panels(dashboard) == ["fake"]


def test_dora_plane_runs_the_plane_for_the_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = tmp_path / "scripts" / "validate-golden-path-dora.sh"
    script.parent.mkdir()
    script.write_text('echo "$APP_REPO $*"; exit 1\n')
    monkeypatch.setattr(dora, "ROOT", tmp_path)
    result = dora.dora_plane("nodejs-fawkes-path")
    assert result.stdout.strip() == "uFawkes/nodejs-fawkes-path --service nodejs-fawkes-path"
    assert result.returncode == 1


def test_provisioned_dashboard_reads_the_configmap(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        calls.append(cmd)
        return type("R", (), {"stdout": json.dumps(_repo_configmap())})()

    monkeypatch.setattr(dora.subprocess, "run", fake_run)
    assert dora.provisioned_dashboard()["uid"] == "ufawkesobs-dora-metrics"
    assert calls == [
        ["kubectl", "get", "configmap", "grafana-dashboard-dora-metrics", "-n", "monitoring", "-o", "json"]
    ]


def test_time_to_restore_needs_the_recovery_time_rule_not_outage_age() -> None:
    """#3671: the age of an open outage is not recovery time; only dora:fdrt_hours:avg30d_by_app counts."""
    assert dora.METRICS["time to restore"] == "dora:fdrt_hours:avg30d_by_app"
    four = [
        _panel("DF", 'dora:deployment_frequency:rate30d_by_app{name=~"$app"}'),
        _panel("LT", 'dora:lead_time_hours:p50_30d_by_app{name=~"$app"}'),
        _panel("CFR", 'dora:change_failure_rate:ratio30d_by_app{name=~"$app"}'),
    ]
    outage_only = {"panels": [*four, _panel("Age", 'dora:outage_age_hours:current_by_app{name=~"$app"}')]}
    assert dora.missing_metrics(outage_only) == ["time to restore"]
    recovery = {"panels": [*four, _panel("FDRT", 'dora:fdrt_hours:avg30d_by_app{name=~"$app"}')]}
    assert dora.missing_metrics(recovery) == []


def _prometheus(value: str | None) -> str:
    result = [] if value is None else [{"metric": {}, "value": [1798400000, value]}]
    return json.dumps({"status": "success", "data": {"result": result}})


def test_staging_sync_count_queries_the_services_staging_syncs(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        calls.append(cmd)
        return type("R", (), {"stdout": _prometheus("7.5")})()

    monkeypatch.setattr(dora.subprocess, "run", fake_run)
    assert dora.staging_sync_count("journey-svc") == 7.5
    (cmd,) = calls
    assert cmd[:3] == ["kubectl", "get", "--raw"]
    path = cmd[3]
    assert path.startswith(
        "/api/v1/namespaces/monitoring/services/prometheus-prometheus:9090/proxy/api/v1/query?query="
    )
    query = urllib.parse.unquote(path.split("query=", 1)[1])
    assert query == 'sum(dora:argocd_syncs:increase30d{name="journey-svc-staging",phase="Succeeded"})'


def test_no_staging_syncs_yet_counts_as_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dora.subprocess, "run", lambda cmd, **kw: type("R", (), {"stdout": _prometheus(None)})())
    assert dora.staging_sync_count("journey-svc") == 0.0


def test_count_rises_once_the_rules_see_the_new_sync() -> None:
    counts = iter([3.0, 3.0, 4.0])
    sleeps: list[float] = []
    assert dora.count_rises(lambda: next(counts), 3.0, timeout=600, interval=60, sleep=sleeps.append)
    assert sleeps == [60, 60]


def test_a_count_that_never_rises_fails_in_bounded_time() -> None:
    import time

    reads = []

    def flat() -> float:
        reads.append(1)
        return 3.0

    start = time.monotonic()
    assert not dora.count_rises(flat, 3.0, timeout=0.2, interval=0.05)
    assert time.monotonic() - start < 1
    assert 1 <= len(reads) <= 6
