"""Pre-commit Validation runs on pull requests and by hand, not again on the push that merges one (#3769)."""

from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/pre-commit.yml"


def triggers() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text())
    return wf.get("on") or wf[True]  # PyYAML reads the bare key `on` as True


def test_a_push_starts_no_run() -> None:
    assert "push" not in triggers()


def test_every_pull_request_to_main_and_a_manual_start_still_run_it() -> None:
    # `Pre-commit · Base` is a required check: a path filter here would leave a pull request waiting for it for ever.
    assert "workflow_dispatch" in triggers()
    pull_request = triggers()["pull_request"]
    assert "main" in pull_request["branches"]
    assert not {"paths", "paths-ignore", "types"} & set(pull_request)
