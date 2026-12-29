"""The Node.js template's GitOps skeleton base matches nodejs-fawkes-path-gitops (#3804, task 3).

Slices 1 and 2 of task 3 in docs/ai-sdlc/java-nodejs-onboarding/plan.md: base/deployment.yaml,
base/analysis.yaml, base/ingress.yaml, base/kustomization.yaml and the beta and prod overlays. The port
is fixed (the plan's Q2, option 1), so the skeleton takes only name and owner. CODEOWNERS,
golden-path-config and the template steps follow in slice 3.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SKELETON = ROOT / "templates" / "nodejs-service" / "gitops-skeleton"
BASE = SKELETON / "base"
VALUES = {"name": "demo-nodejs-fawkes-path", "owner": "paruff"}
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")


def _docs(name: str) -> list[dict]:
    text = PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], (BASE / name).read_text())  # KeyError = unknown value
    return [d for d in yaml.safe_load_all(text) if d]


def _rollout() -> dict:
    return next(d for d in _docs("deployment.yaml") if d["kind"] == "Rollout")


def test_container_listens_on_3000_with_the_nodejs_probe_paths():
    pod = _rollout()["spec"]["template"]
    container = pod["spec"]["containers"][0]
    assert container["ports"] == [{"name": "http", "containerPort": 3000, "protocol": "TCP"}]
    assert container["livenessProbe"]["httpGet"] == {"path": "/health", "port": "http"}
    assert container["readinessProbe"]["httpGet"] == {"path": "/ready", "port": "http"}
    assert pod["metadata"]["annotations"]["prometheus.io/port"] == "3000"
    assert container["image"] == "ghcr.io/paruff/demo-nodejs-fawkes-path:unbuilt"


def test_pod_runs_as_the_buildpacks_user():
    context = _rollout()["spec"]["template"]["spec"]["securityContext"]
    assert (context["runAsUser"], context["runAsGroup"], context["runAsNonRoot"]) == (1001, 1001, True)


def test_metrics_are_scraped_from_slash_metrics():
    monitor = next(d for d in _docs("deployment.yaml") if d["kind"] == "ServiceMonitor")
    assert [e["path"] for e in monitor["spec"]["endpoints"]] == ["/metrics"]


def test_rollout_names_the_analysis_templates_the_base_defines():
    names = {d["metadata"]["name"] for d in _docs("analysis.yaml") if d["kind"] == "AnalysisTemplate"}
    assert names == {"demo-nodejs-fawkes-path-canary-success", "demo-nodejs-fawkes-path-smoke-test"}
    kustomization = yaml.safe_load((BASE / "kustomization.yaml").read_text())
    assert kustomization["resources"] == ["deployment.yaml", "analysis.yaml", "ingress.yaml"]


def test_ingress_sends_the_service_host_to_the_service_port():
    (ingress,) = _docs("ingress.yaml")
    assert ingress["kind"] == "Ingress"
    assert ingress["metadata"]["name"] == "demo-nodejs-fawkes-path"
    assert "annotations" in ingress["metadata"]  # the ApplicationSet patch adds the issuer here
    host = "demo-nodejs-fawkes-path.invalid"  # the ApplicationSet replaces it; .invalid never resolves
    assert ingress["spec"]["tls"] == [{"hosts": [host], "secretName": "demo-nodejs-fawkes-path-tls"}]
    (rule,) = ingress["spec"]["rules"]
    assert rule["host"] == host
    backend = rule["http"]["paths"][0]["backend"]["service"]
    service = next(d for d in _docs("deployment.yaml") if d["kind"] == "Service")
    assert backend == {"name": "demo-nodejs-fawkes-path", "port": {"number": service["spec"]["ports"][0]["port"]}}


def _overlay(name: str) -> dict:
    text = PLACEHOLDER.sub(
        lambda m: VALUES[m.group(1)], (SKELETON / "overlays" / name / "kustomization.yaml").read_text()
    )
    return yaml.safe_load(text)


@pytest.mark.parametrize(("overlay", "namespace"), [("beta", "staging"), ("prod", "prod")])
def test_overlay_sets_the_namespace_the_applicationset_deploys_to_and_the_pull_secret(overlay, namespace):
    kustomization = _overlay(overlay)
    # Staging also sends its own canary traffic (#3556, tests/unit/test_template_canary_traffic.py).
    staging = overlay == "beta"
    assert kustomization["resources"] == ["../../base"] + (["synthetic-traffic.yaml"] if staging else [])
    assert kustomization["namespace"] == namespace
    patches = {p["target"]["kind"]: yaml.safe_load(p["patch"]) for p in kustomization["patches"]}
    traffic = {"analysis": {"templates": [{"templateName": f"{VALUES['name']}-synthetic-traffic"}]}}
    assert patches["Rollout"] == [
        {"op": "replace", "path": "/spec/strategy/canary/analysis/args/1/value", "value": namespace}
    ] + ([{"op": "add", "path": "/spec/strategy/canary/steps/2", "value": traffic}] if staging else [])
    assert patches["ServiceAccount"] == [{"op": "add", "path": "/imagePullSecrets", "value": [{"name": "ghcr-pull"}]}]


def _render(dest: Path) -> None:
    for src in SKELETON.rglob("*"):
        if src.is_file():
            out = dest / src.relative_to(SKELETON)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], src.read_text()))  # KeyError = unknown value


@pytest.mark.skipif(not shutil.which("kubectl"), reason="kubectl renders the kustomization")
@pytest.mark.parametrize(("overlay", "namespace"), [("beta", "staging"), ("prod", "prod")])
def test_skeleton_renders_for_each_environment_the_applicationset_deploys(tmp_path, overlay, namespace):
    _render(tmp_path)
    out = subprocess.run(
        ["kubectl", "kustomize", str(tmp_path / "overlays" / overlay)], capture_output=True, text=True, check=True
    ).stdout
    docs = [d for d in yaml.safe_load_all(out) if d]
    assert {d["metadata"]["namespace"] for d in docs} == {namespace}
    kinds = {d["kind"] for d in docs}
    assert {"Rollout", "Service", "Ingress", "ServiceAccount", "AnalysisTemplate"} <= kinds
    rollout = next(d for d in docs if d["kind"] == "Rollout")
    assert rollout["spec"]["strategy"]["canary"]["analysis"]["args"][1] == {"name": "namespace", "value": namespace}
