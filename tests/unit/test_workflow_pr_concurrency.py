"""A new push cancels older PR runs; runs on main always finish (#3771).

Each workflow below groups pull request runs by PR number and cancels the older one. Every other
run (push to main, schedule, manual) gets its own group keyed on the run id, so a queued main run
is never replaced by a newer one. Merge gate reads only the PR's current head commit, so a
cancelled older run never counts against it.
"""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
NAMES = ["service-python-tests.yml", "security-and-terraform.yml", "platform-policy-ci.yml"]


@pytest.mark.parametrize("name", NAMES)
def test_only_pull_request_runs_are_cancelled(name: str) -> None:
    workflow = yaml.safe_load((WORKFLOWS / name).read_text())
    concurrency = workflow.get("concurrency")
    assert isinstance(concurrency, dict), f"{name} has no concurrency block"
    group = concurrency["group"]
    assert "github.event.pull_request.number" in group, f"{name}: PR runs must share a group per PR"
    assert "github.run_id" in group, f"{name}: non-PR runs need a group of their own"
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"
