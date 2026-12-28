"""Scaffolding a Java service will also create its <repo>-gitops repo (#3804, task 2).

First slice: the base of templates/java-service/gitops-skeleton, a copy of the Python one with the values
of uFawkes/java-fawkes-path-gitops (docs/ai-sdlc/java-nodejs-onboarding/plan.md). The overlays, the
analysis templates and the template steps follow in later slices.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "templates" / "java-service" / "gitops-skeleton" / "base"
VALUES = {"name": "demo-java-fawkes-path", "owner": "paruff"}
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")


def _render(dest: Path) -> Path:
    for src in BASE.glob("*.yaml"):
        dest.joinpath(src.name).write_text(PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], src.read_text()))
    return dest


def _docs(dest: Path) -> list[dict]:
    return [d for f in sorted(dest.glob("*.yaml")) for d in yaml.safe_load_all(f.read_text()) if d]


def _kind(docs: list[dict], kind: str) -> dict:
    return next(d for d in docs if d["kind"] == kind)


def test_container_listens_on_the_fixed_java_port_with_actuator_probes(tmp_path):
    docs = _docs(_render(tmp_path))
    pod = _kind(docs, "Rollout")["spec"]["template"]
    container = pod["spec"]["containers"][0]
    assert container["ports"] == [{"name": "http", "containerPort": 8080, "protocol": "TCP"}]
    assert container["livenessProbe"]["httpGet"]["path"] == "/actuator/health/liveness"
    assert container["readinessProbe"]["httpGet"]["path"] == "/actuator/health/readiness"
    assert container["startupProbe"]["httpGet"]["path"] == "/actuator/health/liveness"
    assert container["image"] == "ghcr.io/paruff/demo-java-fawkes-path:unbuilt"
    assert pod["metadata"]["annotations"]["prometheus.io/port"] == "8080"


def test_metrics_are_scraped_from_the_actuator(tmp_path):
    docs = _docs(_render(tmp_path))
    assert _kind(docs, "Rollout")["spec"]["template"]["metadata"]["annotations"]["prometheus.io/path"] == (
        "/actuator/prometheus"
    )
    assert _kind(docs, "ServiceMonitor")["spec"]["endpoints"][0]["path"] == "/actuator/prometheus"


def test_pod_runs_as_the_buildpacks_user(tmp_path):
    security = _kind(_docs(_render(tmp_path)), "Rollout")["spec"]["template"]["spec"]["securityContext"]
    assert (security["runAsUser"], security["runAsGroup"], security["runAsNonRoot"]) == (1001, 1001, True)


def test_base_has_an_ingress_and_no_port_value(tmp_path):
    assert _kind(_docs(_render(tmp_path)), "Ingress")["metadata"]["name"] == "demo-java-fawkes-path"
    # Q2, option 1: the form asks for no port, so the skeleton must not use one.
    assert not any("values.port" in f.read_text() for f in BASE.glob("*.yaml"))


@pytest.mark.skipif(not shutil.which("kubectl"), reason="kubectl renders the kustomization")
def test_base_builds_with_kustomize(tmp_path):
    out = subprocess.run(
        ["kubectl", "kustomize", str(_render(tmp_path))], capture_output=True, text=True, check=True
    ).stdout
    kinds = sorted(d["kind"] for d in yaml.safe_load_all(out) if d)
    assert kinds == ["Ingress", "Rollout", "Service", "Service", "ServiceAccount", "ServiceMonitor"]
