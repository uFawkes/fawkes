"""The Node.js template's GitOps skeleton base matches nodejs-fawkes-path-gitops (#3804, task 3).

Slice 1 of task 3 in docs/ai-sdlc/java-nodejs-onboarding/plan.md: base/deployment.yaml,
base/analysis.yaml and base/kustomization.yaml. The port is fixed (the plan's Q2, option 1), so the
skeleton takes only name and owner. Ingress, overlays, CODEOWNERS, golden-path-config and the
template steps follow in later slices.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "templates" / "nodejs-service" / "gitops-skeleton" / "base"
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
    assert kustomization["resources"] == ["deployment.yaml", "analysis.yaml"]
