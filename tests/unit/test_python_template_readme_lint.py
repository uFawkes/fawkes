"""A new Python service passes the lint commands its README gives (#4020).

The README's lint commands must be the ones the golden-path pipeline runs, and each
tool must be in the skeleton's requirements-dev.txt.
"""

import re
from pathlib import Path

import yaml

SKELETON = Path(__file__).resolve().parents[2] / "templates" / "python-service" / "skeleton"


def _readme_lint_commands() -> list[str]:
    text = (SKELETON / "README.md").read_text()
    block = re.search(r"# Lint[^\n]*\n(.*?)```", text, re.DOTALL)
    assert block, "README has no '# Lint' block"
    return [line.strip() for line in block.group(1).splitlines() if line.strip()]


def _pipeline_lint_commands() -> list[str]:
    # The pipeline file holds template placeholders, so read the lint step's script as text.
    text = (SKELETON / "tekton-pipeline.yaml").read_text()
    script = re.search(r"- name: lint\n(.*?)(?=\n\s*- name: )", text, re.DOTALL)
    assert script, "pipeline has no lint step"
    return re.findall(r"^\s*(ruff [^\n]+)$", script.group(1), re.MULTILINE)


def test_readme_lint_commands_are_the_pipelines() -> None:
    readme = [" ".join(c.split()[:-2]) if c.endswith("app/ tests/") else c for c in _readme_lint_commands()]
    pipeline = [" ".join(c.split()[:-1]) for c in _pipeline_lint_commands()]
    assert pipeline, "no ruff commands found in the pipeline's lint step"
    assert readme == pipeline


def test_every_readme_lint_tool_is_in_requirements_dev() -> None:
    pinned = {
        line.split("==")[0].strip()
        for line in (SKELETON / "requirements-dev.txt").read_text().splitlines()
        if "==" in line
    }
    tools = {c.split()[0] for c in _readme_lint_commands()}
    assert tools <= pinned, tools - pinned


def test_pipeline_yaml_still_parses_without_placeholders() -> None:
    text = re.sub(r"\$\{\{[^}]*\}\}", "x", (SKELETON / "tekton-pipeline.yaml").read_text())
    assert list(yaml.safe_load_all(text))
