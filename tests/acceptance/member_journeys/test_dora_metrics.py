"""Steps for dora_metrics.feature (AC-BETA-05) against a dev cluster.

The dashboard is read from the ConfigMap Grafana provisions it from, because Grafana's API needs a Grafana sign-in
(#3052). Counting one new deployment uses the journey service (see test_self_serve_delivery.py): the run reads its
staging sync count, pushes one marker commit, waits for staging to run it, then waits for the count to rise. It skips
without JOURNEY_SERVICE or JOURNEY_GITHUB_TOKEN, and the feature keeps @wip until a nightly run has passed it.

Settings: JOURNEY_SERVICE, JOURNEY_OWNER, JOURNEY_GITHUB_TOKEN, JOURNEY_TIMEOUT (seconds per wait, default 1500).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

sys.path.insert(0, str(Path(__file__).parent))
import dora
import journey_delivery

SERVICE = os.environ.get("JOURNEY_SERVICE", "")
OWNER = os.environ.get("JOURNEY_OWNER", "uFawkes")
TIMEOUT = float(os.environ.get("JOURNEY_TIMEOUT", "1500"))
INTERVAL = 60.0

scenarios("dora_metrics.feature")


@when(parsers.parse('I open the DORA metrics dashboard in Grafana for "{path}"'), target_fixture="dashboard")
def open_dashboard(path: str) -> dict:
    return {"path": path, "json": dora.provisioned_dashboard()}


@then("it shows deployment frequency, lead time, change failure rate and time to restore")
def shows_four_metrics(dashboard: dict) -> None:
    missing = dora.missing_metrics(dashboard["json"])
    assert not missing, f"the DORA dashboard has no per-service panel for {missing}"


@then("each comes from Fawkes recording rules, not sample data")
def from_recording_rules(dashboard: dict) -> None:
    sample = dora.sample_data_panels(dashboard["json"])
    assert not sample, f"these DORA panels draw sample data: {sample}"
    result = dora.dora_plane(dashboard["path"])
    assert result.returncode == 0, (
        f"the DORA plane failed for {dashboard['path']}:\n{(result.stdout + result.stderr)[-2000:]}"
    )


@given("my service was deployed to staging since the last measurement", target_fixture="deployment")
def new_deployment() -> dict:
    token = os.environ.get("JOURNEY_GITHUB_TOKEN")
    if not SERVICE or not token:
        pytest.skip("counting one deployment needs JOURNEY_SERVICE and JOURNEY_GITHUB_TOKEN (the journey service)")
    before = dora.staging_sync_count(SERVICE)
    sha = journey_delivery.push_marker(f"{OWNER}/{SERVICE}", token)
    reached = journey_delivery.wait_for(
        lambda: journey_delivery.run_plane("gitops", SERVICE, sha).returncode == 0, TIMEOUT, INTERVAL
    )
    assert reached, f"staging never ran {sha[:7]}"
    return {"before": before, "sha": sha}


@then("its deployment frequency counts that deployment")
def counted(deployment: dict) -> None:
    rose = dora.count_rises(lambda: dora.staging_sync_count(SERVICE), deployment["before"], TIMEOUT, INTERVAL)
    assert rose, (
        f"{SERVICE}-staging still counts {deployment['before']} successful syncs after {deployment['sha'][:7]} "
        f"reached staging ({TIMEOUT:.0f}s)"
    )
