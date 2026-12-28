"""The example configs in examples/ validate against the schema and render (#3081, ADR-045).

Each example is checked with scripts/validate-config.py and rendered with scripts/render-config.py into a
scratch copy of the files the renderer writes, so an example that drifts from the schema or the renderer
fails here. The renderer validates with check-jsonschema first; without it these tests skip.
Plan: docs/ai-sdlc/deployment-config/plan.md.
"""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
VALIDATE = ROOT / "scripts" / "validate-config.py"
RENDER = ROOT / "scripts" / "render-config.py"
EXPECTED = {
    "github-azure.fawkes.config.yaml",
    "github-aws.fawkes.config.yaml",
    "github-self-hosted.fawkes.config.yaml",
}

pytestmark = pytest.mark.skipif(shutil.which("check-jsonschema") is None, reason="check-jsonschema not installed")


def _targets() -> list[str]:
    """The files render-config.py writes, read from the script so new targets are copied too."""
    spec = importlib.util.spec_from_file_location("render_config", RENDER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.TARGETS)


def test_each_expected_example_exists() -> None:
    present = {p.name for p in EXAMPLES.glob("*.yaml")} if EXAMPLES.is_dir() else set()
    assert EXPECTED <= present, f"missing examples: {sorted(EXPECTED - present)}"


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example_validates_and_renders(name: str, tmp_path: Path) -> None:
    example = EXAMPLES / name
    assert example.is_file(), f"{name} not found in examples/"
    head = example.read_text().split("schemaVersion", 1)[0]
    assert "Verified:" in head, f"{name} must state what is verified above its first key"

    checked = subprocess.run([sys.executable, VALIDATE, example], capture_output=True, text=True, check=False)
    assert checked.returncode == 0, checked.stdout + checked.stderr

    out = tmp_path / "out"
    for rel in _targets():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, out / rel)
    rendered = subprocess.run(
        [sys.executable, RENDER, example, "--root", out], capture_output=True, text=True, check=False
    )
    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
