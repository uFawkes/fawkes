"""pre-commit-local names real hooks, matches CI's layers and never runs a fixer over all files (#3939)."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILL = (ROOT / ".agents/skills/pre-commit-local/SKILL.md").read_text()
CONFIG = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/pre-commit.yml").read_text())
HOOK_IDS = {hook["id"] for repo in CONFIG["repos"] for hook in repo["hooks"]}
LAYERS = ("Base", "Language", "Tool", "Platform")


def skill_layer(name: str) -> set[str]:
    """Hook ids in backticks on the skill's layer-mapping row for `name`."""
    row = re.search(rf"^\| {name} +\|(.*)$", SKILL, re.MULTILINE)
    assert row, f"no {name} row in the layer table"
    return set(re.findall(r"`([^`]+)`", row.group(1)))


def ci_layer(name: str) -> set[str]:
    """Hook ids the `Pre-commit · <name>` job runs."""
    job = next(j for j in WORKFLOW["jobs"].values() if j.get("name") == f"Pre-commit · {name}")
    script = "\n".join(step.get("run", "") for step in job["steps"])
    return set(re.findall(r"pre-commit run ([\w-]+)", script))


@pytest.mark.parametrize("layer", LAYERS)
def test_layer_hooks_exist(layer):
    assert skill_layer(layer) <= HOOK_IDS, f"not in .pre-commit-config.yaml: {skill_layer(layer) - HOOK_IDS}"


@pytest.mark.parametrize("layer", LAYERS)
def test_layer_matches_ci(layer):
    assert skill_layer(layer) == ci_layer(layer)


def test_no_command_runs_hooks_on_all_files():
    fenced = "\n".join(re.findall(r"```.*?```", SKILL, re.DOTALL))
    runs = [line for line in fenced.splitlines() if re.search(r"pre-commit run|make lint|make validate", line)]
    assert runs, "the skill shows no pre-commit command"
    assert not [line for line in runs if re.search(r"--all-files|--files|make ", line)]
