"""A template's onboarding PR adds one config file and cannot write a plan.

The python-service template opens a PR adding platform/apps/golden-paths/<repo>/config.yaml. The artifact-chain
gate blocked every one of them for having no plan.md (uFawkes/fawkes#4006).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "platform/apps/golden-paths/orders-fawkes-path/config.yaml"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _check(repo: Path, changed: list[str]) -> int:
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/check-artifact-chain.sh", repo / "scripts")
    shutil.copy(ROOT / ".artifact-chain-paths", repo)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "test")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "chore: init")
    _git(repo, "switch", "-qc", "pr")
    for name in changed:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("name: x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "feat: change")
    return subprocess.run(["bash", "scripts/check-artifact-chain.sh", "main", "HEAD"], cwd=repo, check=False).returncode


def test_an_onboarding_config_needs_no_plan(tmp_path: Path) -> None:
    assert _check(tmp_path, [CONFIG]) == 0


@pytest.mark.parametrize(
    "changed",
    [
        ["platform/apps/golden-paths/orders-fawkes-path/deployment.yaml"],
        ["platform/apps/golden-paths/orders-fawkes-path/extra/config.yaml"],
        [CONFIG, "platform/bootstrap/golden-paths-applicationset.yaml"],
    ],
)
def test_other_platform_changes_still_need_a_plan(tmp_path: Path, changed: list[str]) -> None:
    assert _check(tmp_path, changed) == 1
