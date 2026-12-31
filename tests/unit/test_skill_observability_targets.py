"""The observability skills point at the deployed collector and at directories Argo CD syncs (#3939)."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / ".agents" / "skills"
WRITING_SKILLS = ["observability", "slo-burn-rate-alert"]


def applications() -> list[dict]:
    apps = []
    for path in (ROOT / "platform").rglob("*.yaml"):
        try:
            docs = list(yaml.safe_load_all(path.read_text()))
        except yaml.YAMLError:
            continue
        apps += [d for d in docs if isinstance(d, dict) and d.get("kind") == "Application"]
    return apps


def synced_paths() -> set[str]:
    paths = set()
    for app in applications():
        spec = app.get("spec", {})
        for source in [spec.get("source")] + (spec.get("sources") or []):
            if source and source.get("path"):
                paths.add(source["path"].rstrip("/"))
    return paths


def collector_http_url() -> str:
    """OTLP/HTTP URL of the Service the otel-collector Application's chart renders."""
    app = yaml.safe_load((ROOT / "platform/apps/opentelemetry/otel-collector-application.yaml").read_text())
    release, chart = app["metadata"]["name"], app["spec"]["source"]["chart"]
    values = yaml.safe_load(app["spec"]["source"]["helm"]["values"])
    assert values["service"]["enabled"] is True
    assert values["ports"]["otlp-http"]["enabled"] is True
    # the chart's fullname: the release name if it already contains the chart name, else release-chart
    fullname = release if chart in release else f"{release}-{chart}"
    namespace = app["spec"]["destination"]["namespace"]
    return f"http://{fullname}.{namespace}.svc.cluster.local:{values['ports']['otlp-http']['servicePort']}"


def test_observability_names_the_deployed_collector():
    skill = (SKILLS / "observability" / "SKILL.md").read_text()
    url = collector_http_url()
    assert url in skill
    endpoints = set(re.findall(r"https?://[\w.-]*otel-collector[\w.-]*:\d+", skill))
    assert endpoints == {url}


@pytest.mark.parametrize("name", WRITING_SKILLS)
def test_write_targets_are_synced_by_argocd(name):
    skill = (SKILLS / name / "SKILL.md").read_text()
    targets = set(re.findall(r"`(platform/[\w./-]+)/`", skill))
    assert targets, f"{name} names no platform/ directory to write to"
    assert targets <= synced_paths(), f"no Argo CD Application syncs {targets - synced_paths()}"
