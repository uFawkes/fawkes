"""Prometheus on AKS was OOM-killed at 2Gi moments after each start: 147 restarts by 2026-12-28 (#3813)."""

from pathlib import Path

import yaml

APP = Path(__file__).resolve().parents[2] / "platform/apps/prometheus/prometheus-application.yaml"


def test_prometheus_has_4gi_of_burst_and_the_same_requests() -> None:
    apps = [d for d in yaml.safe_load_all(APP.read_text()) if d and d["kind"] == "Application"]
    source = next(a for a in apps if a["metadata"]["name"] == "prometheus-stack")["spec"]
    source = source.get("source") or next(s for s in source["sources"] if "helm" in s)
    helm = source["helm"]
    values = helm.get("valuesObject") or yaml.safe_load(helm["values"])
    resources = values["prometheus"]["prometheusSpec"]["resources"]
    assert resources["limits"]["memory"] == "4Gi"
    assert resources["requests"] == {"cpu": "250m", "memory": "512Mi"}
