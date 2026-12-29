"""A scaffolded GitOps repo deploys the image the golden-path pipeline pushes (#3891).

The GitHub triggers build ghcr.io/paruff/<repo> whatever the repository's owner is, and the pipeline's
promote step rewrites only lines that name that image. An owner with capitals (uFawkes) also makes an
invalid image reference.
"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
VALUES = {"name": "demo-fawkes-path", "owner": "uFawkes", "port": "8000"}
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")


@pytest.mark.parametrize("language", ["python", "java", "nodejs"])
def test_rollout_runs_the_image_the_pipeline_pushes(language):
    path = ROOT / "templates" / f"{language}-service" / "gitops-skeleton" / "base" / "deployment.yaml"
    text = PLACEHOLDER.sub(lambda m: VALUES[m.group(1)], path.read_text())
    rollout = next(d for d in yaml.safe_load_all(text) if d and d["kind"] == "Rollout")
    images = [c["image"] for c in rollout["spec"]["template"]["spec"]["containers"]]
    assert images == ["ghcr.io/paruff/demo-fawkes-path:unbuilt"]
