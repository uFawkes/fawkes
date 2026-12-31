"""Scaffolding a Java service will also create its <repo>-gitops repo (#3804, task 2).

Slices 2a and 2b: templates/java-service/gitops-skeleton, a copy of the Python one with the values of
uFawkes/java-fawkes-path-gitops (docs/ai-sdlc/java-nodejs-onboarding/plan.md): the base, its canary
analysis templates, and the beta and prod overlays. CODEOWNERS and the template steps follow in 2c.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SKELETON = ROOT / "templates" / "java-service" / "gitops-skeleton"
BASE = SKELETON / "base"
VALUES = {"name": "demo-java-fawkes-path", "owner": "paruff"}
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")


def _render(dest: Path) -> Path:
    """Render the whole skeleton into dest and return dest/base."""
    for src in SKELETON.rglob("*.yaml"):
        out = dest / src.relative_to(SKELETON)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], src.read_text()))
    return dest / "base"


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
    assert kinds == [
        "AnalysisTemplate",
        "AnalysisTemplate",
        "Ingress",
        "Rollout",
        "Service",
        "Service",
        "ServiceAccount",
        "ServiceMonitor",
    ]


def _templates(tmp_path) -> dict[str, dict]:
    docs = _docs(_render(tmp_path))
    return {d["metadata"]["name"]: d for d in docs if d["kind"] == "AnalysisTemplate"}


def test_rollout_names_only_analysis_templates_the_base_defines(tmp_path):
    docs = _docs(_render(tmp_path))
    canary = _kind(docs, "Rollout")["spec"]["strategy"]["canary"]
    named = {t["templateName"] for t in canary["analysis"]["templates"]}
    named |= {t["templateName"] for s in canary["steps"] if "analysis" in s for t in s["analysis"]["templates"]}
    expected = {"demo-java-fawkes-path-canary-success", "demo-java-fawkes-path-smoke-test"}
    assert named == set(_templates(tmp_path)) == expected


def test_canary_error_rate_reads_the_micrometer_metric(tmp_path):
    query = _templates(tmp_path)["demo-java-fawkes-path-canary-success"]["spec"]["metrics"][0]["provider"]
    # Spring Boot's Micrometer counter, as the live java-fawkes-path-gitops queries; not http_requests_total.
    assert "http_server_requests_seconds_count" in query["prometheus"]["query"]
    assert "http_requests_total" not in query["prometheus"]["query"]


def test_smoke_test_probes_paths_the_java_app_serves(tmp_path):
    args = {a["name"]: a.get("value") for a in _templates(tmp_path)["demo-java-fawkes-path-smoke-test"]["spec"]["args"]}
    # The skeleton app serves /api/health and the actuator; it has no handler at /.
    assert args["paths"] == "/api/health /actuator/health/readiness"


@pytest.mark.skipif(not shutil.which("kubectl"), reason="kubectl renders the kustomization")
@pytest.mark.parametrize(("overlay", "namespace"), [("beta", "staging"), ("prod", "prod")])
def test_overlay_builds_into_its_namespace(tmp_path, overlay, namespace):
    base = _render(tmp_path)
    out = subprocess.run(
        ["kubectl", "kustomize", str(base.parent / "overlays" / overlay)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    docs = [d for d in yaml.safe_load_all(out) if d]
    assert {d["metadata"].get("namespace") for d in docs} == {namespace}
    args = _kind(docs, "Rollout")["spec"]["strategy"]["canary"]["analysis"]["args"]
    assert {a["name"]: a.get("value") for a in args}["namespace"] == namespace
    assert _kind(docs, "ServiceAccount")["imagePullSecrets"] == [{"name": "ghcr-pull"}]
