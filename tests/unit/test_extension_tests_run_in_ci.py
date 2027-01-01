"""The test workflow's discovery step finds the extension code, not only services/."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS = ["extensions/ai/services/rag", "extensions/data-platform/services/data-quality"]


@pytest.mark.unit
def test_discovery_lists_extensions_beside_services(tmp_path: Path) -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/service-python-tests.yml").read_text())
    step = next(s for s in workflow["jobs"]["discover"]["steps"] if s.get("id") == "discover")
    output = tmp_path / "output"
    env = {**os.environ, "EVENT_NAME": "push", "GITHUB_OUTPUT": str(output)}

    subprocess.run(["bash", "-c", step["run"]], cwd=ROOT, env=env, check=True, capture_output=True)

    matrix = json.loads(output.read_text().removeprefix("matrix="))
    assert set(EXTENSIONS) <= set(matrix)
    assert "fawkes-devex-service" in matrix
    # "on" is read as the boolean True by YAML 1.1
    assert "extensions/**" in workflow[True]["pull_request"]["paths"]
