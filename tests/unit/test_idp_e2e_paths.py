"""IDP E2E runs on main only when something it builds, applies or runs changes (#3770).

Pull requests already filter by path (#2397); pushes to main now use the same list, and the daily schedule and manual
runs stay unfiltered. A path missing from the list would hide a fault, so every local file or directory the job's
steps build, apply or test must fall under one of the listed paths.
"""

import re
from fnmatch import fnmatch
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/idp-e2e-tests.yml").read_text())
# PyYAML reads the bare key `on` as the boolean True.
TRIGGERS = WORKFLOW.get("on", WORKFLOW.get(True))
STEPS = WORKFLOW["jobs"]["e2e-tests"]["steps"]
# What a step builds, applies or runs: `docker build ... ./dir`, `kubectl apply -k dir` or `-f file`, `pytest file`.
INPUT = re.compile(r"(?:docker build -t \S+\s+|apply\s+(?:--server-side\s+)?-[kf]\s+|pytest\s+-q\s+)(\.?/?[\w./-]+)")


def covered(path: str, globs: list[str]) -> bool:
    path = path.removeprefix("./").rstrip("/")
    return any(fnmatch(path, g) or path == g.removesuffix("/**") or fnmatch(path + "/x", g) for g in globs)


def step_inputs() -> list[str]:
    found = []
    for step in STEPS:
        for match in INPUT.finditer(step.get("run", "").replace("\\\n", " ")):
            if not match.group(1).startswith("http"):
                found.append(match.group(1))
    return found


def test_push_to_main_uses_the_pull_request_paths() -> None:
    assert TRIGGERS["push"]["branches"] == ["main"]
    assert TRIGGERS["push"].get("paths") == TRIGGERS["pull_request"]["paths"]


def test_the_schedule_and_manual_runs_stay_unfiltered() -> None:
    assert TRIGGERS["schedule"]
    assert "workflow_dispatch" in TRIGGERS


def test_the_workflow_itself_is_an_input() -> None:
    assert ".github/workflows/idp-e2e-tests.yml" in TRIGGERS["push"]["paths"]


def test_every_file_the_job_builds_applies_or_runs_is_listed() -> None:
    inputs = step_inputs()
    assert len(inputs) >= 6, inputs  # two images, three applies, the smoke test
    missing = [p for p in inputs if not covered(p, TRIGGERS["push"]["paths"])]
    assert not missing, f"steps read paths the trigger doesn't list: {missing}"


def test_no_step_is_a_placeholder() -> None:
    """A step that only writes an empty report looks like a passing suite (#3770)."""
    for step in STEPS:
        assert "placeholder" not in step.get("name", "").lower(), step["name"]
        assert 'tests="0" />' not in step.get("run", ""), step.get("name")
