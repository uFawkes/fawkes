"""scripts/scaffold-smoke.sh runs the pipeline's own Python lint and tests on a rendered skeleton (#2602).

The script renders templates/python-service/skeleton with the form's defaults into a temporary folder and runs the
commands of the lint-and-test task in platform/apps/tekton/golden-path-pipeline.yaml. These tests hold the two sets of
commands equal, and check that a skeleton copy with a lint error fails. They create no repository.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "scaffold-smoke.sh"
PIPELINE = ROOT / "platform" / "apps" / "tekton" / "golden-path-pipeline.yaml"
SKELETON = ROOT / "templates" / "python-service" / "skeleton"


def _commands(text: str) -> list[str]:
    """The command lines of a shell snippet: continuations joined, shebang, set -eu, comments and blanks dropped."""
    joined = re.sub(r"\\\n\s*", " ", text)
    lines = [" ".join(line.split()) for line in joined.splitlines()]
    return [line for line in lines if line and not line.startswith(("#", "set -eu"))]


def _pipeline_steps() -> dict[str, list[str]]:
    docs = [d for d in yaml.safe_load_all(PIPELINE.read_text()) if d and d.get("kind") == "Pipeline"]
    (task,) = [t for d in docs for t in d["spec"]["tasks"] if t["name"] == "lint-and-test"]
    return {step["name"]: _commands(step["script"]) for step in task["taskSpec"]["steps"]}


def _script_function(name: str) -> list[str]:
    match = re.search(rf"^{name}\(\) \{{\n(.*?)^\}}", SCRIPT.read_text(), re.MULTILINE | re.DOTALL)
    assert match, f"no {name}() in {SCRIPT.name}"
    return _commands(match.group(1))


def test_the_pipeline_task_still_has_a_lint_and_a_test_step() -> None:
    steps = _pipeline_steps()
    assert set(steps) == {"lint", "test"}
    assert all(steps.values())


@pytest.mark.parametrize(("function", "step"), [("lint", "lint"), ("unit_tests", "test")])
def test_the_script_runs_exactly_the_pipelines_commands(function: str, step: str) -> None:
    assert _script_function(function) == _pipeline_steps()[step]


@pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff not installed")
def test_a_skeleton_copy_with_a_lint_error_fails(tmp_path: Path) -> None:
    broken = tmp_path / "skeleton"
    shutil.copytree(SKELETON, broken)
    (broken / "app" / "broken.py").write_text("import json\n")  # an unused import: ruff check fails (F401)
    # pip is stubbed so nothing is installed; ruff is the one already on PATH.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "pip").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "pip").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    run = subprocess.run(
        ["bash", str(SCRIPT), "--skeleton", str(broken), "--no-venv"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=300,
    )
    assert run.returncode != 0, run.stdout + run.stderr
    assert "F401" in run.stdout + run.stderr
    assert "lint failed" in run.stdout + run.stderr


def test_an_unknown_placeholder_stops_the_render(tmp_path: Path) -> None:
    odd = tmp_path / "skeleton"
    shutil.copytree(SKELETON, odd)
    (odd / "extra.txt").write_text("${{ values.notAFormField }}\n")
    run = subprocess.run(
        ["bash", str(SCRIPT), "--skeleton", str(odd), "--no-venv"], capture_output=True, text=True, check=False
    )
    assert run.returncode == 2, run.stdout + run.stderr
    assert "notAFormField" in run.stderr
