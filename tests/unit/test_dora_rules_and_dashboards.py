"""Keep DORA recording rules, deployed dashboards and Grafana datasources in sync.

Known gaps are listed as constants and asserted for EXACT equality: a new drift
fails the test, and so does fixing a gap without deleting its entry.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
REFERENCE_RULES = "platform/apps/prometheus/rules/dora.yml"
PROM_APP = "platform/apps/prometheus/prometheus-application.yaml"
DASHBOARDS_DIR = "platform/apps/grafana-dashboards"

# All empty since #2310. Add an entry only with an issue that will remove it.
KNOWN_MISSING_FROM_LIVE: set[str] = set()
KNOWN_ALERTS_MISSING_FROM_LIVE: set[str] = set()
KNOWN_UNPRODUCED_SERIES: set[str] = set()
KNOWN_UNPROVISIONED_UIDS: set[str] = set()

# uFawkesObs has 30-day rules of these names, sometimes with another unit, so a panel states ours (#2310).
SHARED_RULE_UNITS = {
    "dora:deployment_frequency:rate7d": "(per day)",
    "dora:lead_time_hours:p50_7d": "(hours)",
    "dora:change_failure_rate:ratio7d": "(%)",
    "dora:rework_rate:ratio": "(extra syncs per app)",
}

# Series fawkes does not produce itself; every entry is used by a live or reference rule.
EXTERNAL_SERIES = {
    "argocd_app_sync_total",  # Argo CD controller metrics
    "argocd_app_info",  # Argo CD controller metrics
    "tekton_pipelines_controller_pipelinerun_duration_seconds_bucket",  # Tekton controller
    "ALERTS_FOR_STATE",  # Prometheus itself, from the ArgoCDAppDegraded alert
    # The nightly canary run reports its own sync and run duration so the rules can subtract them (#3057).
    "fawkes_canary_argocd_syncs_total",
    "fawkes_canary_pipelinerun_duration_seconds_bucket",
    # Deploy events from CI/CD tools Fawkes doesn't run, through the OTel collector (#3179).
    "cdevents_service_deployed_total",
    "cdevents_change_lead_time_seconds",
    "fawkes_repo_deployment_frequency_per_day",  # services/dora-metrics/app/main.py
    "fawkes_repo_lead_time_hours",  # services/dora-metrics/app/main.py
    "nginx_ingress_controller_requests",  # ingress-nginx controller, for availability (#3031)
    "fawkes_service_change_lead_time_hours",  # services/dora-metrics/app/service_lead_time.py
    "prometheus_tsdb_lowest_timestamp_seconds",  # Prometheus itself, its oldest sample (#3932)
}

# The chart provisions these implicitly (kube-prometheus-stack sidecar); not verifiable from manifests.
IMPLICIT_DATASOURCE_UIDS = {"prometheus", "alertmanager"}

PROMQL_WORDS = {
    "sum", "avg", "min", "max", "count", "rate", "increase", "irate", "histogram_quantile",
    "last_over_time", "avg_over_time", "max_over_time", "min_over_time", "sum_over_time",
    "count_over_time", "stddev_over_time", "absent", "absent_over_time", "vector", "scalar",
    "time", "clamp_min", "clamp_max", "label_replace", "label_join", "by", "without", "on",
    "ignoring", "group_left", "group_right", "or", "and", "unless", "bool", "offset", "topk",
    "bottomk", "abs", "ceil", "floor", "round", "changes", "delta", "deriv", "resets", "sort",
    "sort_desc",
}  # fmt: skip


def _rules(root: Path, ref: bool) -> list[dict[str, Any]]:
    if ref:
        groups = yaml.safe_load((root / REFERENCE_RULES).read_text())["groups"]
        return [r for g in groups for r in g["rules"]]
    app = yaml.safe_load((root / PROM_APP).read_text())
    values = yaml.safe_load(app["spec"]["source"]["helm"]["values"])  # values is a YAML string
    rule_map = _find_key(values, "additionalPrometheusRulesMap")
    return [r for m in rule_map.values() for g in m["groups"] for r in g["rules"]]


def _find_key(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            if (found := _find_key(v, key)) is not None:
                return found
    return None


def reference_records(root: Path) -> tuple[set[str], set[str]]:
    rules = _rules(root, True)
    return {r["record"] for r in rules if "record" in r}, {r["alert"] for r in rules if "alert" in r}


def live_records(root: Path) -> tuple[set[str], set[str]]:
    # The live map holds only DORA groups (dora-alerts, dora-metrics), so no filtering.
    rules = _rules(root, False)
    return {r["record"] for r in rules if "record" in r}, {r["alert"] for r in rules if "alert" in r}


def live_rule_inputs(root: Path) -> set[str]:
    return {s for r in _rules(root, False) for s in series_in_expr(r["expr"])}


def _panels(panels: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for p in panels:
        yield p
        yield from _panels(p.get("panels", []))


def _dashboards(root: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    kust = yaml.safe_load((root / DASHBOARDS_DIR / "kustomization.yaml").read_text())
    for name in kust["resources"]:
        resource = yaml.safe_load((root / DASHBOARDS_DIR / name).read_text())
        # The folder also deploys an alert rule (#3722) and the production probe (#3031); dashboards are ConfigMaps.
        if resource.get("kind", "ConfigMap") != "ConfigMap":
            continue
        for blob in resource["data"].values():
            yield name, json.loads(blob)


def dashboard_expressions(root: Path) -> Iterator[tuple[str, str, str, str]]:
    for name, dash in _dashboards(root):
        for panel in _panels(dash.get("panels", [])):
            for target in panel.get("targets", []):
                if target.get("expr"):
                    yield name, dash.get("title", ""), panel.get("title", ""), target["expr"]


def series_in_expr(expr: str) -> set[str]:
    # shortcut: regex tokenizer, not a parser; fine for these dashboards, upgrade if PromQL gets fancier.
    expr = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", expr)
    expr = re.sub(r"\{[^}]*\}|\[[^\]]*\]|\$\{[^}]*\}|\$\w+|\boffset\s+\d+\w+", " ", expr)
    expr = re.sub(r"\b(?:by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", " ", expr)
    names = re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*(?!\s*\()(?![a-zA-Z0-9_:])", expr)
    return {n for n in names if n not in PROMQL_WORDS}


def unproduced_series(root: Path) -> set[tuple[str, str, str]]:
    """(dashboard file, panel title, series) for series no live rule or external source produces."""
    produced = live_records(root)[0] | EXTERNAL_SERIES
    return {
        (f, panel, s)
        for f, _, panel, expr in dashboard_expressions(root)
        for s in series_in_expr(expr)
        if s not in produced
    }


def datasource_uids(root: Path) -> set[tuple[str, str, str]]:
    """(dashboard file, panel title, uid) for every panel/target datasource uid."""
    found = set()
    for name, dash in _dashboards(root):
        for panel in _panels(dash.get("panels", [])):
            for ds in [panel.get("datasource"), *(t.get("datasource") for t in panel.get("targets", []))]:
                uid = ds.get("uid") if isinstance(ds, dict) else None
                if uid and not uid.startswith(("-- ", "$")) and uid != "grafana":
                    found.add((name, panel.get("title", ""), uid))
    return found


def provisioned_uids(root: Path) -> set[str]:
    app = yaml.safe_load((root / PROM_APP).read_text())
    values = yaml.safe_load(app["spec"]["source"]["helm"]["values"])
    extra = _find_key(values, "additionalDataSources") or []
    return {d["uid"] for d in extra if "uid" in d} | IMPLICIT_DATASOURCE_UIDS


def unprovisioned_uids(root: Path) -> set[tuple[str, str, str]]:
    ok = provisioned_uids(root)
    return {t for t in datasource_uids(root) if t[2] not in ok}


# --- real manifests ---------------------------------------------------------


def _drift_msg(what: str, actual: set[Any], known: set[Any]) -> str:
    return (
        f"{what}: new drift {sorted(actual - known)}; "
        f"fixed but still listed (delete the entry from the KNOWN_* constant) {sorted(known - actual)}"
    )


def test_not_vacuous() -> None:
    assert live_records(ROOT)[0]
    assert list(_dashboards(ROOT))
    assert list(dashboard_expressions(ROOT))


def test_reference_and_live_records_match() -> None:
    ref, live = reference_records(ROOT)[0], live_records(ROOT)[0]
    assert ref - live == KNOWN_MISSING_FROM_LIVE, _drift_msg(
        "reference-only records", ref - live, KNOWN_MISSING_FROM_LIVE
    )
    assert not live - ref, f"live records absent from {REFERENCE_RULES}: {sorted(live - ref)}"


def test_reference_and_live_alerts_match() -> None:
    ref, live = reference_records(ROOT)[1], live_records(ROOT)[1]
    assert ref - live == KNOWN_ALERTS_MISSING_FROM_LIVE, _drift_msg(
        "reference-only alerts", ref - live, KNOWN_ALERTS_MISSING_FROM_LIVE
    )
    assert not live - ref, f"live alerts absent from {REFERENCE_RULES}: {sorted(live - ref)}"


def test_live_rules_have_the_reference_expressions() -> None:
    """promtool tests only the reference file, so a fix missing from the live copy would pass (#3724)."""

    def expressions(reference: bool) -> dict[str, str]:
        return {r.get("record") or r["alert"]: " ".join(r["expr"].split()) for r in _rules(ROOT, reference)}

    assert expressions(False) == expressions(True)


def test_live_rule_inputs_are_known_sources() -> None:
    unknown = live_rule_inputs(ROOT) - EXTERNAL_SERIES - live_records(ROOT)[0]
    assert not unknown, f"live rules read series not in EXTERNAL_SERIES: {sorted(unknown)}"


def test_dashboard_series_are_produced() -> None:
    gaps = unproduced_series(ROOT)
    series = {s for _, _, s in gaps}
    detail = sorted(g for g in gaps if g[2] not in KNOWN_UNPRODUCED_SERIES)
    assert series == KNOWN_UNPRODUCED_SERIES, (
        f"new unproduced series (file, panel, series): {detail}; "
        f"fixed but still listed (delete from KNOWN_UNPRODUCED_SERIES): {sorted(KNOWN_UNPRODUCED_SERIES - series)}"
    )


def test_dashboard_datasource_uids_are_provisioned() -> None:
    gaps = unprovisioned_uids(ROOT)
    assert {u for _, _, u in gaps} == KNOWN_UNPROVISIONED_UIDS, (
        f"unprovisioned datasource uids (file, panel, uid): {sorted(gaps)}"
    )


def test_one_dora_dashboard_is_deployed() -> None:
    assert [name for name, _ in _dashboards(ROOT)] == ["dora-metrics-dashboard-configmap.yaml"]


def test_shared_rule_panels_name_their_unit() -> None:
    missing = [
        (panel, rule)
        for _, _, panel, expr in dashboard_expressions(ROOT)
        for rule, unit in SHARED_RULE_UNITS.items()
        # `count(...)` health checks show how many series exist, not the value.
        if rule in expr and not expr.startswith("count(") and unit not in panel
    ]
    assert not missing, f"panel title must state the unit: {missing}"


def test_pipeline_run_time_is_not_shown_as_lead_time() -> None:
    """`dora:lead_time_hours:*` is Tekton run time. DORA's lead time runs from commit to production."""
    panels = {
        panel["title"]: panel.get("description", "")
        for _, dash in _dashboards(ROOT)
        for panel in _panels(dash.get("panels", []))
        for target in panel.get("targets", [])
        if "dora:lead_time_hours:" in target.get("expr", "") and not target["expr"].startswith("count(")
    }
    assert panels, "no panel shows dora:lead_time_hours"
    mislabelled = [title for title in panels if "lead time" in title.lower() or "Pipeline Run Time" not in title]
    assert not mislabelled, f"these panels show pipeline run time but don't say so: {mislabelled}"
    legends = [
        target.get("legendFormat", "")
        for _, dash in _dashboards(ROOT)
        for panel in _panels(dash.get("panels", []))
        for target in panel.get("targets", [])
        if "dora:lead_time_hours:" in target.get("expr", "")
    ]
    assert not [text for text in legends if "lead time" in text.lower()], legends
    unexplained = [title for title, text in panels.items() if "not DORA's change lead time" not in text]
    assert not unexplained, f"the description must say it stands in for lead time: {unexplained}"


def test_deploy_events_are_counted_not_increased() -> None:
    """Prometheus gets one sample per deploy event: increase() gave 0 for one deploy and 2.42 for two (#3179)."""
    for ref in (True, False):
        exprs = [r["expr"] for r in _rules(ROOT, ref) if "cdevents_" in r["expr"]]
        assert exprs
        assert not [e for e in exprs if "increase(" in e or "rate(" in e]
        assert all('deployment_environment_name="production"' in e for e in exprs)


# AC-BETA-05: per service, labelled `name` like the Argo CD application.
PER_APP_RULES = {
    "dora:deployment_frequency:rate7d_by_app",
    "dora:change_failure_rate:ratio7d_by_app",
    "dora:change_failure_rate:incident_ratio7d_by_app",  # #1805 criterion 4
    "dora:lead_time_hours:p50_7d_by_app",
    "dora:outage_age_hours:current_by_app",
}


def test_change_failure_rate_panel_shows_the_rate_from_incidents() -> None:
    """#1805 criterion 4: CFR from incidents after deploys sits beside the failed-sync rate."""
    exprs = {expr for _, _, panel, expr in dashboard_expressions(ROOT) if panel == "Change Failure Rate (%), 7d"}
    assert "dora:change_failure_rate:ratio7d" in exprs
    assert "dora:change_failure_rate:incident_ratio7d" in exprs


def test_per_app_rules_are_live_grouped_by_app_and_shown() -> None:
    rules = {r["record"]: r["expr"] for r in _rules(ROOT, False) if "record" in r}
    assert PER_APP_RULES <= set(rules)
    lead_time = rules.pop("dora:lead_time_hours:p50_7d_by_app")
    assert all("by (name)" in rules[name] for name in PER_APP_RULES & set(rules))
    # Tekton has no service label: the name comes from the `<service>-pipeline` convention.
    assert "label_replace(" in lead_time
    assert '"name", "$1", "pipeline", "(.+)-pipeline"' in lead_time
    shown = {s for _, _, _, expr in dashboard_expressions(ROOT) for s in series_in_expr(expr)}
    assert PER_APP_RULES <= shown, f"no panel shows: {sorted(PER_APP_RULES - shown)}"


def test_golden_path_pipelines_follow_the_name_the_lead_time_rule_reads() -> None:
    # Scaffolded services run the shared pipeline, not a copy of their own (#4048).
    docs = yaml.safe_load_all((ROOT / "platform/apps/tekton/golden-path-pipeline.yaml").read_text())
    assert [d["metadata"]["name"] for d in docs if d and d["kind"] == "Pipeline"] == ["python-fawkes-path-pipeline"]


# --- red paths on fixtures --------------------------------------------------


def _fixture(tmp_path: Path, ref: list[str], live: list[str], expr: str, nested: bool = False) -> Path:
    def rules(names: list[str]) -> list[dict[str, str]]:
        return [{"record": n, "expr": "up"} for n in names]

    (tmp_path / REFERENCE_RULES).parent.mkdir(parents=True)
    (tmp_path / REFERENCE_RULES).write_text(yaml.safe_dump({"groups": [{"name": "g", "rules": rules(ref)}]}))
    values = {"x": {"additionalPrometheusRulesMap": {"m": {"groups": [{"name": "g", "rules": rules(live)}]}}}}
    app = {"spec": {"source": {"helm": {"values": yaml.safe_dump(values)}}}}
    (tmp_path / PROM_APP).write_text(yaml.safe_dump(app))
    d = tmp_path / DASHBOARDS_DIR
    d.mkdir(parents=True)
    panel: dict[str, Any] = {"title": "P1", "targets": [{"expr": expr}]}
    if nested:
        panel = {"title": "Row", "panels": [panel]}
    (d / "kustomization.yaml").write_text(yaml.safe_dump({"resources": ["cm.yaml"]}))
    cm = {"data": {"d.json": json.dumps({"title": "D", "panels": [panel]})}}
    (d / "cm.yaml").write_text(yaml.safe_dump(cm))
    return tmp_path


def test_rule_missing_from_live_is_reported(tmp_path: Path) -> None:
    root = _fixture(tmp_path, ["a:b", "c:d"], ["a:b"], "a:b")
    assert reference_records(root)[0] - live_records(root)[0] == {"c:d"}


def test_unproduced_series_is_reported_with_panel(tmp_path: Path) -> None:
    root = _fixture(tmp_path, ["a:b"], ["a:b"], "sum(a:b) + dora_made_up_total")
    assert unproduced_series(root) == {("cm.yaml", "P1", "dora_made_up_total")}


def test_nested_row_panel_target_is_found(tmp_path: Path) -> None:
    root = _fixture(tmp_path, [], [], "up", nested=True)
    assert list(dashboard_expressions(root)) == [("cm.yaml", "D", "P1", "up")]


def test_series_in_expr() -> None:
    cases = {
        'last_over_time(dora_cfr_pct{team_id=~"$team_id"}[$window]) * 100': {"dora_cfr_pct"},
        'histogram_quantile(0.5, sum(tekton_x_bucket{status="success"}) by (le)) / 3600': {"tekton_x_bucket"},
        "count(dora:lead_time_hours:p50_30d) or vector(0)": {"dora:lead_time_hours:p50_30d"},
        "(sum(a_total) - count(count by (name) (a_total))) / count(count by (name) (a_total))": {"a_total"},
        'avg(time() - ALERTS_FOR_STATE{alertname="X"}) or vector(0)': {"ALERTS_FOR_STATE"},
        'sum(increase(argocd_app_sync_total{phase="Failed"}[30d])) / sum(rate(b[${__interval}]))': {
            "argocd_app_sync_total",
            "b",
        },
    }
    for expr, expected in cases.items():
        assert series_in_expr(expr) == expected, expr


def test_lead_time_rules_cover_30_days_not_the_life_of_tekton() -> None:
    for ref in (True, False):
        rules = {r["record"]: r["expr"] for r in _rules(ROOT, ref) if "record" in r}
        # The reference rules read Tekton's buckets through a helper that also removes canary runs (#3057).
        helper = rules.get("dora:pipelinerun_duration_bucket_all:increase30d", "")
        for name in ("dora:lead_time_hours:p50_30d", "dora:lead_time_hours:p50_30d_by_app"):
            expr = rules[name] + helper
            assert "increase(tekton_pipelines_controller_pipelinerun_duration_seconds_bucket{" in expr, name
            assert "[30d]" in expr, name


def test_open_outage_age_is_not_labelled_recovery_time() -> None:
    config = (ROOT / DASHBOARDS_DIR / "dora-metrics-dashboard-configmap.yaml").read_text()
    for wrong in ("FDRT Band", "Mean time to restore"):
        assert wrong not in config, wrong
    assert "Current Outage Age" in config
    # Only a panel that reads the recovery time rule may say recovery time (#3032, #3033).
    for _, _, panel, expr in dashboard_expressions(ROOT):
        if "Recovery Time" in panel:
            assert expr.startswith("dora:fdrt_hours:"), (panel, expr)
        if "outage_age" in expr:
            assert "Recovery" not in panel, panel


def _rows(dash: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Panels under each row, in the order Grafana lists them (rows here are not collapsed)."""
    rows: dict[str, list[dict[str, Any]]] = {}
    current = ""
    for panel in dash["panels"]:
        if panel.get("type") == "row":
            current = panel["title"]
            rows[current] = list(panel.get("panels", []))
        else:
            rows.setdefault(current, []).append(panel)
    return rows


# #3671 batch 3: lead time panels read the commit-to-production series. Its own `service` label is the
# scraped Service, so the measured service is `exported_service`. The OTel collector has also sent the series
# without that label (30 Dec 2026), which drew a second line named "Value", so the queries require it.
LEAD_TIME_SERIES = "fawkes_service_change_lead_time_hours"
# Services other CI/CD tools deploy have their lead time from deploy events (#3179), under the same label.
EVENT_LEAD_TIME = "dora:event_lead_time_hours:p50_7d_by_service"
LEAD_TIME = f'max by (exported_service) ({LEAD_TIME_SERIES}{{exported_service!=""}}) or {EVENT_LEAD_TIME}'
LEAD_TIME_BY_SERVICE = (
    f'max by (exported_service) ({LEAD_TIME_SERIES}{{exported_service!="",exported_service=~"$app"}})'
    f' or {EVENT_LEAD_TIME}{{exported_service=~"$app"}}'
)


@pytest.mark.parametrize(
    ("title", "expr"),
    [
        ("Change Lead Time (hours), 30d", LEAD_TIME),
        ("Change Lead Time Trend (hours), 30d", LEAD_TIME),
        ("Change Lead Time Band (hours), 30d", LEAD_TIME),
        ("Change Lead Time by service (hours), 30d", LEAD_TIME_BY_SERVICE),
    ],
)
def test_lead_time_panels_show_commit_to_production(title: str, expr: str) -> None:
    (panel,) = [p for p in _panels(_dora_dashboard()["panels"]) if p.get("title") == title]
    (target,) = panel["targets"]
    assert target["expr"] == expr
    assert target["legendFormat"] == "{{exported_service}}"
    for text in ("first commit", "production", "python-fawkes-path"):
        assert text in panel["description"], text
    assert panel["fieldConfig"]["defaults"]["noValue"] == "No change deployed in 30 days"


def test_every_panel_titled_change_lead_time_reads_the_lead_time_series() -> None:
    wrong = [
        (panel, expr)
        for _, _, panel, expr in dashboard_expressions(ROOT)
        if "Change Lead Time" in panel and LEAD_TIME_SERIES not in expr
    ]
    assert not wrong, wrong


def test_pipeline_run_time_keeps_its_own_row() -> None:
    rows = _rows(_dora_dashboard())
    panels = rows["Pipeline run time (not one of the five metrics)"]
    assert {p["title"] for p in panels} == {"Pipeline Run Time (hours), 7d", "Pipeline Run Time Trend (hours), 7d"}


def test_five_metrics_row_has_recovery_time_and_reliability_and_rework_is_not_dora() -> None:
    """#3033: the five DORA 2026 metrics in one row, rework rate on its own panel not labelled DORA."""
    ((_, dash),) = list(_dashboards(ROOT))
    rows = _rows(dash)
    five = next(title for title in rows if "Five Key Metrics" in title)
    exprs = {t["expr"] for p in rows[five] for t in p.get("targets", [])}
    for rule in (
        "dora:deployment_frequency:rate7d",
        LEAD_TIME,
        "dora:change_failure_rate:ratio7d",
        "dora:fdrt_hours:avg7d",
        "dora:availability:ratio7d_by_service",
    ):
        assert rule in exprs, f"{rule} not in the {five!r} row"
    assert "dora:rework_rate:ratio" not in exprs
    rework = [(row, p) for row, panels in rows.items() for p in panels
              if any("dora:rework_rate:ratio" in t.get("expr", "") for t in p.get("targets", []))]  # fmt: skip
    assert rework
    for row, panel in rework:
        for text in (row, panel["title"], panel.get("description", "")):
            assert "DORA" not in text, (row, panel["title"])


def test_outage_age_is_not_published_as_recovery_time() -> None:
    # dora:fdrt_hours:* is the length of change-caused incidents that cleared (#3032), never the age of open outages.
    for ref in (True, False):
        rules = [r for r in _rules(ROOT, ref) if "record" in r]
        records = {r["record"] for r in rules}
        assert {"dora:outage_age_hours:current", "dora:outage_age_hours:current_by_app"} <= records
        fdrt = [r for r in rules if r["record"].startswith("dora:fdrt_hours")]
        names = {f"dora:fdrt_hours:avg{window}{split}" for window in ("30d", "7d") for split in ("", "_by_app")}
        assert {r["record"] for r in fdrt} == names
        for rule in fdrt:
            assert "outage_age" not in rule["expr"]
            assert "dora:change_incident_recovery_seconds:by_app" in rule["expr"]


def test_prometheus_keeps_more_data_than_the_longest_rule_window() -> None:
    # The lead time rules also read the day before their 30-day window.
    app = yaml.safe_load((ROOT / PROM_APP).read_text())
    values = yaml.safe_load(app["spec"]["source"]["helm"]["values"])
    retention = _find_key(values, "retention")
    assert retention.endswith("d") and int(retention[:-1]) > 31, retention


@pytest.mark.parametrize("reference", [True, False], ids=["reference", "live"])
def test_the_30_day_rules_run_rarely_enough_to_spare_the_disk(reference: bool) -> None:
    """Every 30s their 30-day reads kept Prometheus's 20Gi disk saturated (NodeDiskIOSaturation, 2026-12-22)."""
    if reference:
        groups = yaml.safe_load((ROOT / REFERENCE_RULES).read_text())["groups"]
    else:
        app = yaml.safe_load((ROOT / PROM_APP).read_text())
        values = yaml.safe_load(app["spec"]["source"]["helm"]["values"])
        groups = _find_key(values, "additionalPrometheusRulesMap")["dora-metrics"]["groups"]
    interval = next(g["interval"] for g in groups if g["name"] == "dora-metrics")
    assert interval.endswith("m"), interval
    minutes = int(interval[:-1])
    # At least 2m to cut the reads; under the 5m lookback so the records never go stale between passes; and
    # short enough that the 60s-600s window in dora:change_incident:by_app is seen at least twice.
    assert 2 <= minutes <= 4, interval


def test_no_open_outage_is_not_shown_as_a_performance_band() -> None:
    panels = [
        p
        for _, dash in _dashboards(ROOT)
        for p in _panels(dash["panels"])
        if any(t.get("expr") == "dora:outage_age_hours:current" for t in p.get("targets", []))
    ]
    assert panels
    for panel in panels:
        title = panel["title"]
        assert "Band" not in title and "Elite" not in panel["description"], title
        defaults = panel["fieldConfig"]["defaults"]
        assert "green" not in [s["color"] for s in defaults["thresholds"]["steps"]], title
        assert defaults["mappings"][0]["options"]["0"]["text"] == "No open outage", title


# #3932: Prometheus holds about 14 days, so a panel may show 30 days only of what the dora-metrics service reads from
# GitHub: lead time per service, and uFawkes/fawkes itself.
GITHUB_SERIES = ("dora:fawkes_repo_", LEAD_TIME_SERIES)


def test_no_panel_reads_more_prometheus_history_than_there_is() -> None:
    dash = _dora_dashboard()
    exprs = [t["expr"] for p in _panels(dash["panels"]) for t in p.get("targets", []) if t.get("expr")]
    rules = {s for e in [*exprs, _service_variable()["query"]] for s in re.findall(r"dora:[\w:]+", e)}
    assert [r for r in sorted(rules) if "30d" in r and not r.startswith("dora:fawkes_repo_")] == []
    assert dash["time"] == {"from": "now-7d", "to": "now"}


def test_each_panel_title_states_the_window_of_its_value() -> None:
    wrong = []
    for panel in _panels(_dora_dashboard()["panels"]):
        exprs = [t.get("expr", "") for t in panel.get("targets", [])]
        if not any("7d" in e or "30d" in e for e in exprs) or any(e.startswith("count(") for e in exprs):
            continue
        window = "30d" if any(s in e for e in exprs for s in GITHUB_SERIES) else "7d"
        if not panel["title"].endswith(f", {window}"):
            wrong.append((panel["title"], window))
        if window == "7d" and re.search(r"30.?d", json.dumps([panel.get("description", ""), panel["targets"]])):
            wrong.append((panel["title"], "text still says 30 days"))
    assert not wrong, wrong


def test_deployment_frequency_bands_are_per_day_and_agree() -> None:
    """The value is per day, so its limits are too: 30, 4 and 1 a month are 1, 4/30 and 1/30 a day (#4078)."""
    panels = [
        p
        for p in _panels(_dora_dashboard()["panels"])
        if p["type"] in {"stat", "timeseries"}
        and [t.get("expr") for t in p.get("targets", [])] == ["dora:deployment_frequency:rate7d"]
    ]
    assert len(panels) == 3
    for panel in panels:
        steps = panel["fieldConfig"]["defaults"]["thresholds"]["steps"]
        assert [s["color"] for s in steps] == ["red", "orange", "yellow", "green"], panel["title"]
        assert steps[0]["value"] is None
        assert [s["value"] for s in steps[1:]] == pytest.approx([1 / 30, 4 / 30, 1], abs=1e-4), panel["title"]
    bands = "Elite (>=30 a month), High (>=4 a month), Medium (>=1 a month), Low (<1 a month)"
    for panel in panels:
        if panel["type"] == "stat":
            assert bands in panel["description"], panel["title"]


def test_lead_time_panels_name_every_measured_service() -> None:
    source = (ROOT / "services/dora-metrics/app/lead_time.py").read_text()
    services = re.search(r"^LEAD_TIME_SERVICES = \((.*)\)$", source, re.MULTILINE)
    assert services
    measured = re.findall(r'"([\w-]+)"', services[1])
    assert len(measured) > 1
    panels = [p for p in _panels(_dora_dashboard()["panels"]) if LEAD_TIME_SERIES in json.dumps(p.get("targets", []))]
    assert panels
    missing = [(p["title"], s) for p in panels for s in measured if s not in p["description"]]
    assert not missing, missing


def test_dora_dashboard_has_no_duplicate_panels_or_wrong_frequency_unit() -> None:
    for name, dash in _dashboards(ROOT):
        ids = [p["id"] for p in _panels(dash["panels"])]
        assert len(ids) == len(set(ids)), f"{name}: duplicate panel ids in {sorted(ids)}"
        assert "Deployments / 30d" not in json.dumps(dash), f"{name}: the rule is per day"


# Grafana 13.4.0 alert list panel (public/app/plugins/panel/alertlist/types.ts):
# the Alertmanager-list keys (active, inhibited, suppressed, unprocessed) are gone (#3168).
GRAFANA_13_ALERTLIST_STATES = {"firing", "pending", "recovering", "noData", "normal", "error"}


def test_alert_list_panels_use_grafana_13_state_keys_and_alerts_that_exist() -> None:
    live = [r for r in _rules(ROOT, False) if "alert" in r]
    assert live, "no live alert rules found"
    matchers = {f'{k}="{v}"' for r in live for k, v in r.get("labels", {}).items()}
    found = 0
    for name, dash in _dashboards(ROOT):
        for panel in _panels(dash["panels"]):
            if panel.get("type") != "alertlist":
                continue
            found += 1
            opts = panel["options"]
            where = f"{name}: {panel['title']}"
            assert set(opts["stateFilter"]) <= GRAFANA_13_ALERTLIST_STATES, where
            assert opts["stateFilter"].get("firing") is True, f"{where}: must show firing alerts"
            assert opts["groupMode"] in {"default", "custom"}, where
            assert "groupByMode" not in opts, f"{where}: Grafana 12 option"
            assert opts["alertInstanceLabelFilter"] in matchers, f"{where}: filter matches no live alert label"
    assert found, "no alertlist panel found"


# #3671: Argo CD's apps are <service>-staging and <service>-prod since #3115, but the run-time rule names the
# service alone (from <service>-pipeline). The Service variable lists services, and each per-service query
# matches the service with or without the suffix, so choosing one service fills every per-service panel.
def _dora_dashboard() -> dict[str, Any]:
    return next(dash for name, dash in _dashboards(ROOT) if name == "dora-metrics-dashboard-configmap.yaml")


def _service_variable() -> dict[str, Any]:
    return next(v for v in _dora_dashboard()["templating"]["list"] if v["name"] == "app")


def _variable_value(app: str) -> str:
    """The value Grafana shows for one Argo CD app name: the regex's first capture group, as Grafana takes it."""
    regex = _service_variable().get("regex", "")
    assert regex.startswith("/") and regex.endswith("/"), regex
    match = re.search(regex[1:-1], app)
    return match.group(1) if match and match.groups() else app


@pytest.mark.parametrize(
    ("app", "service"),
    [
        ("python-fawkes-path-staging", "python-fawkes-path"),
        ("python-fawkes-path-prod", "python-fawkes-path"),
        ("beta-check", "beta-check"),
        ("prod-tools-staging", "prod-tools"),
    ],
)
def test_the_service_variable_lists_services_not_apps(app: str, service: str) -> None:
    assert _variable_value(app) == service


def test_the_service_variable_lists_services_other_tools_deploy() -> None:
    # dora:deploys:count7d holds the Argo CD apps and the services known only from deploy events (#3179).
    assert _service_variable()["query"] == "label_values(dora:deploys:count7d, name)"


def test_the_panels_say_which_numbers_include_deploy_events() -> None:
    combined = [
        p
        for p in _panels(_dora_dashboard()["panels"])
        for t in p.get("targets", [])
        if re.match(
            r"dora:(deployment_frequency:rate7d|change_failure_rate:ratio7d)|max by .*lead_time", t.get("expr", "")
        )
    ]
    assert len(combined) >= 8
    missing = [p["title"] for p in combined if "deploy events" not in p.get("description", "")]
    assert not missing, missing


def _per_service_targets() -> list[tuple[str, dict[str, Any]]]:
    return [
        (panel["title"], target)
        for panel in _panels(_dora_dashboard().get("panels", []))
        for target in panel.get("targets", [])
        if "_by_app" in target.get("expr", "")
    ]


def _name_regex(expr: str, value: str) -> str:
    """The name matcher of a per-service query with $app set to `value`, as Prometheus anchors it."""
    match = re.search(r'name=~"([^"]*)"', expr)
    assert match, expr
    return "^(?:" + match.group(1).replace("$app", value).replace("\\\\", "\\") + ")$"


@pytest.mark.parametrize(
    ("value", "series", "shown"),
    [
        ("python-fawkes-path", "python-fawkes-path-staging", True),
        ("python-fawkes-path", "python-fawkes-path-prod", True),
        ("python-fawkes-path", "python-fawkes-path", True),  # the run-time rule's name
        ("python-fawkes-path", "python-fawkes-path-other", False),
        ("python-fawkes-path", "java-fawkes-path-staging", False),
        (".*", "java-fawkes-path-prod", True),  # All
    ],
)
def test_each_per_service_query_matches_the_service_with_or_without_its_environment(
    value: str, series: str, shown: bool
) -> None:
    targets = _per_service_targets()
    assert len(targets) >= 5
    for title, target in targets:
        assert "$app" in target["expr"], title  # tests/unit/test_journey_dora.py looks for it
        assert bool(re.match(_name_regex(target["expr"], value), series)) == shown, (title, target["expr"])


def test_staging_and_production_stay_separate_lines() -> None:
    for title, target in _per_service_targets():
        assert "{{name}}" in target.get("legendFormat", ""), title
        assert not re.match(r"\s*(sum|avg|max|min|count)\b", target["expr"]), (title, target["expr"])


def test_the_run_time_panel_says_every_language_shares_one_pipeline() -> None:
    (panel,) = [
        p
        for p in _panels(_dora_dashboard().get("panels", []))
        if p.get("title") == "Pipeline Run Time by service (hours), 7d"
    ]
    assert "python-fawkes-path-pipeline" in panel["description"]
    assert "every language" in panel["description"].lower()


# #3671: failed deployment recovery time per service. dora:fdrt_hours:avg7d_by_app keeps the labels of the
# per-app incident series it averages, so it has no `by (name)` of its own and is not in PER_APP_RULES.
RECOVERY_BY_APP = 'dora:fdrt_hours:avg7d_by_app{name=~"($app)(-staging|-prod)?"}'


def test_recovery_time_is_shown_per_service_beside_outage_age() -> None:
    per_service = _rows(_dora_dashboard())["Per service (Argo CD application)"]
    by_title = {p["title"]: p for p in per_service}
    recovery = [p for p in per_service if any(t.get("expr") == RECOVERY_BY_APP for t in p.get("targets", []))]
    assert len(recovery) == 1, sorted(by_title)
    (panel,) = recovery
    assert panel["title"] == "Failed Deployment Recovery Time by service (hours), 7d"
    assert panel["targets"][0]["legendFormat"] == "{{name}}"
    assert panel["fieldConfig"]["defaults"]["unit"] == "h"
    text = panel.get("description", "") + panel["fieldConfig"]["defaults"].get("noValue", "")
    assert "change-caused incident" in text and "cleared" in text, text
    # Outage age keeps its own panel and name.
    outage = by_title["Current Outage Age by service (hours)"]
    assert outage["targets"][0]["expr"].startswith("dora:outage_age_hours:current_by_app{")
