"""The artifact-chain check skips bots that can't write a plan.md, and no one else."""

import re
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/artifact-chain.yml"


def test_only_the_bots_that_cannot_write_a_plan_are_exempt() -> None:
    """Image bumps come from the fawkes-gitops app, so its PRs could never pass (#4103)."""
    steps = [s for job in yaml.safe_load(WORKFLOW.read_text())["jobs"].values() for s in job["steps"]]
    condition = next(s["if"] for s in steps if s.get("name") == "Check this PR's artifact chain")
    exempt = re.findall(r"github\.event\.pull_request\.user\.login != '([^']+)'", condition)
    assert sorted(exempt) == ["dependabot[bot]", "fawkes-gitops[bot]", "github-actions[bot]"]
    assert "||" not in condition
