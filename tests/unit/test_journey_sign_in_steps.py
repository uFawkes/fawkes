"""The sign_in journey runs the step each scenario names (tests/acceptance/member_journeys/test_sign_in.py).

On AKS the DORA dashboard scenario was skipped, not run: "I open {front_door}" also matched its step (#3416). This runs
that scenario with the calls to Argo CD, Dex and Grafana replaced, so it passes only if its own steps ran. The Backstage
front door runs the same way through backstage_dex (#3418), and skips with its reason where FAWKES_BACKSTAGE_URL is not
set.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

JOURNEYS = Path(__file__).resolve().parents[1] / "acceptance" / "member_journeys"
FAKES = """
import sys
sys.path.insert(0, {journeys!r})
import argocd_dex, backstage_dex, grafana_dex
argocd_dex.sign_in = lambda *a, **k: object()
backstage_dex.sign_in = lambda *a, **k: object()
backstage_dex.user = lambda session, url: {{
    "profile": {{"email": "fawkes-test-developer@fawkes.test"}},
    "backstageIdentity": {{"identity": {{"userEntityRef": "user:default/fawkes-test-developer"}}}},
}}
backstage_dex.issuer = lambda info: {issuer!r}
grafana_dex.sign_in = lambda *a, **k: object()
grafana_dex.dashboard = lambda session, url, uid: {{"dashboard": {{"uid": uid}}, "meta": {{"canSave": {can_save}}}}}
"""


def _run_scenario(
    tmp_path: Path, selector: str, can_save: bool = False, issuer: str = "", backstage_url: str = ""
) -> str:
    (tmp_path / "fake_dex.py").write_text(FAKES.format(journeys=str(JOURNEYS), can_save=can_save, issuer=issuer))
    env = {
        **os.environ,
        "PYTHONPATH": str(tmp_path),
        "FAWKES_ARGOCD_URL": "http://argocd.test",
        "FAWKES_GRAFANA_URL": "http://grafana.test",
        "FAWKES_DEX_DEVELOPER_PASSWORD": "unused",
    }
    env.pop("FAWKES_BACKSTAGE_URL", None)
    if backstage_url:
        env["FAWKES_BACKSTAGE_URL"] = backstage_url
    args = ["-o", "addopts=", "-p", "no:cacheprovider", "-p", "fake_dex", "-rs", "-k", selector]
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *args, str(JOURNEYS / "test_sign_in.py")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return result.stdout + result.stderr


@pytest.mark.parametrize(("can_save", "outcome"), [(False, "1 passed"), (True, "1 failed")])
def test_the_dashboard_scenario_checks_whether_grafana_lets_a_developer_save(
    tmp_path: Path, can_save: bool, outcome: str
) -> None:
    output = _run_scenario(tmp_path, "dashboards", can_save=can_save)
    assert outcome in output, output


@pytest.mark.parametrize(
    ("issuer", "outcome"), [("https://argocd.test/api/dex", "1 passed"), ("https://backstage.test", "1 failed")]
)
def test_the_backstage_front_door_signs_in_through_dex(tmp_path: Path, issuer: str, outcome: str) -> None:
    output = _run_scenario(tmp_path, "Backstage", issuer=issuer, backstage_url="http://backstage.test")
    assert outcome in output, output


def test_the_backstage_front_door_says_why_it_skips_without_a_url(tmp_path: Path) -> None:
    output = _run_scenario(tmp_path, "Backstage", issuer="https://argocd.test/api/dex")
    assert "1 skipped" in output, output
    assert "FAWKES_BACKSTAGE_URL is not set" in output, output
