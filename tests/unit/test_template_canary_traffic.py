"""A scaffolded service's staging canary sends its own requests (#3556); production's does not.

The same change as the four reference GitOps repos: a canary step in overlays/beta, not a background
analysis, where a Job still running at the end of a rollout is marked Inconclusive.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
VALUES = {"name": "demo-fawkes-path", "owner": "paruff", "port": "8000"}
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")
TRAFFIC = "demo-fawkes-path-synthetic-traffic"
LANGUAGES = ["python", "java", "nodejs"]


def _render(language: str, overlay: str, tmp_path: Path) -> dict[tuple[str, str], dict]:
    skeleton = ROOT / "templates" / f"{language}-service" / "gitops-skeleton"
    for src in skeleton.rglob("*.yaml"):
        out = tmp_path / src.relative_to(skeleton)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], src.read_text()))
    kubectl = shutil.which("kubectl")
    if kubectl is None:
        pytest.skip("kubectl is not installed")
    built = subprocess.run(
        [kubectl, "kustomize", str(tmp_path / "overlays" / overlay)], capture_output=True, text=True, check=True
    )
    return {(d["kind"], d["metadata"]["name"]): d for d in yaml.safe_load_all(built.stdout) if d}


def _traffic_steps(docs: dict) -> list[int]:
    steps = docs[("Rollout", VALUES["name"])]["spec"]["strategy"]["canary"]["steps"]
    return [i for i, s in enumerate(steps) if {"templateName": TRAFFIC} in s.get("analysis", {}).get("templates", [])]


@pytest.mark.parametrize("language", LANGUAGES)
def test_staging_sends_traffic_after_the_smoke_test(language, tmp_path):
    docs = _render(language, "beta", tmp_path)
    assert _traffic_steps(docs) == [2]
    template = docs[("AnalysisTemplate", TRAFFIC)]["spec"]
    args = {a["name"]: a["value"] for a in template["args"]}
    smoke = docs[("AnalysisTemplate", f"{VALUES['name']}-smoke-test")]["spec"]["args"]
    assert args["target-url"] == f"http://{VALUES['name']}-canary"
    assert args["paths"] == next(a["value"] for a in smoke if a["name"] == "paths")
    job = template["metrics"][0]["provider"]["job"]["spec"]
    # The last error-rate measurement is 210 s after the rollout starts.
    assert 210 <= int(args["seconds"]) < job["activeDeadlineSeconds"]
    assert job["template"]["metadata"]["labels"]["app"] != VALUES["name"]
    script = job["template"]["spec"]["containers"][0]["args"][0]
    assert "{{args.target-url}}" in script and "${{" not in script, "Backstage would try to render it"


@pytest.mark.parametrize("language", LANGUAGES)
def test_production_sends_none(language, tmp_path):
    docs = _render(language, "prod", tmp_path)
    assert _traffic_steps(docs) == []
    assert ("AnalysisTemplate", TRAFFIC) not in docs
