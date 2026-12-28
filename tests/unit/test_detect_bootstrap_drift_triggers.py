"""Detect Bootstrap Drift runs daily and by hand, not on push (#3809).

A push run compared Git with the cluster seconds after a merge, before Argo CD had
applied it, so it went red on the change itself. Owner decision, 28 December 2026:
remove the push trigger, keep the daily and manual runs.
"""

from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/detect-bootstrap-drift.yml"


def triggers() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text())
    # PyYAML reads the bare key `on` as True.
    return doc.get("on", doc.get(True))


def test_the_drift_check_does_not_run_on_push() -> None:
    assert "push" not in triggers()


def test_the_drift_check_still_runs_daily_and_by_hand() -> None:
    on = triggers()
    assert set(on) == {"schedule", "workflow_dispatch"}
    assert on["schedule"] == [{"cron": "0 6 * * *"}]
