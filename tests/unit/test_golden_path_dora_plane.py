"""The DORA verification plane passes only when Prometheus has the service's values (#2312)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="jq not installed")


@pytest.mark.parametrize(("result", "exit_code"), [([{"value": [0, "1.5"]}], 0), ([], 1)])
def test_plane_follows_prometheus(tmp_path: Path, result: list, exit_code: int) -> None:
    (tmp_path / "scripts").mkdir()
    script = tmp_path / "scripts" / "validate-golden-path-dora.sh"
    shutil.copy(ROOT / "scripts" / script.name, script)
    # The plane sources its shared helper from scripts/lib (--expect-sha, #3057).
    (tmp_path / "scripts" / "lib").mkdir()
    shutil.copy(ROOT / "scripts" / "lib" / "expect-sha.sh", tmp_path / "scripts" / "lib" / "expect-sha.sh")
    kubectl = tmp_path / "kubectl"
    kubectl.write_text(f"#!/bin/sh\ncat <<'JSON'\n{json.dumps({'data': {'result': result}})}\nJSON\n")
    kubectl.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    run = subprocess.run(["bash", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert run.returncode == exit_code, run.stdout + run.stderr


# Since #3115 the Argo CD apps are <service>-staging and <service>-prod, so the series carry those names (#3671).
STUB = """#!/bin/sh
case "$*" in
  *{svc}-staging%22*) [ -n "$STAGING" ] && echo '{{"data":{{"result":[{{"value":[0,"'"$STAGING"'"]}}]}}}}' && exit 0 ;;
  *{svc}-prod%22*) [ -n "$PROD" ] && echo '{{"data":{{"result":[{{"value":[0,"'"$PROD"'"]}}]}}}}' && exit 0 ;;
esac
echo '{{"data":{{"result":[]}}}}'
"""


@pytest.mark.parametrize(
    ("staging", "prod", "exit_code", "shown"),
    [
        ("0.5", "0.25", 0, "0.25"),
        ("0.5", "", 0, "no value for 'python-fawkes-path-prod'"),
        ("", "0.25", 1, "no value for 'python-fawkes-path-staging'"),
    ],
    ids=["staging-and-prod", "staging-only", "prod-only"],
)
def test_plane_reads_the_staging_and_prod_apps(
    tmp_path: Path, staging: str, prod: str, exit_code: int, shown: str
) -> None:
    """A -staging value is required from both rules; the -prod value is shown but never fails the plane."""
    (tmp_path / "scripts" / "lib").mkdir(parents=True)
    script = tmp_path / "scripts" / "validate-golden-path-dora.sh"
    shutil.copy(ROOT / "scripts" / script.name, script)
    shutil.copy(ROOT / "scripts" / "lib" / "expect-sha.sh", tmp_path / "scripts" / "lib" / "expect-sha.sh")
    kubectl = tmp_path / "kubectl"
    kubectl.write_text(STUB.format(svc="python-fawkes-path"))
    kubectl.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "STAGING": staging, "PROD": prod}
    run = subprocess.run(["bash", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert run.returncode == exit_code, run.stdout + run.stderr
    assert shown in run.stdout


def test_plane_reads_only_rules_prometheus_can_fill() -> None:
    """Prometheus holds about 14 days, so a 30-day rule never covers its window (#3932)."""
    script = ROOT / "scripts" / "validate-golden-path-dora.sh"
    run = subprocess.run(
        ["bash", "-c", 'source "$1"; printf "%s\\n" "${RULES[@]}"', "_", str(script)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert run.stdout.split() == ["dora:deployment_frequency:rate7d_by_app", "dora:change_failure_rate:ratio7d_by_app"]


# One reply per rule: FREQUENCY and FAILURE are the -staging values, empty for no series.
RULE_STUB = """#!/bin/sh
case "$*" in
  *-prod%22*) value="" ;;
  *deployment_frequency*) value="$FREQUENCY" ;;
  *change_failure_rate*) value="$FAILURE" ;;
esac
[ -n "$value" ] && echo '{"data":{"result":[{"value":[0,"'"$value"'"]}]}}' || echo '{"data":{"result":[]}}'
"""


@pytest.mark.parametrize(
    ("frequency", "failure", "exit_code"),
    [("0", "", 0), ("0.5", "", 1), ("", "", 1), ("", "0", 1)],
    ids=["quiet-week", "deploys-without-a-rate", "no-series", "no-frequency"],
)
def test_a_week_with_only_canary_deploys_has_no_failure_rate_and_passes(
    tmp_path: Path, frequency: str, failure: str, exit_code: int
) -> None:
    """Canary syncs are subtracted, so a quiet week leaves 0 deploys, and a rate over 0 deploys has no value (#3932)."""
    (tmp_path / "scripts" / "lib").mkdir(parents=True)
    script = tmp_path / "scripts" / "validate-golden-path-dora.sh"
    shutil.copy(ROOT / "scripts" / script.name, script)
    shutil.copy(ROOT / "scripts" / "lib" / "expect-sha.sh", tmp_path / "scripts" / "lib" / "expect-sha.sh")
    kubectl = tmp_path / "kubectl"
    kubectl.write_text(RULE_STUB)
    kubectl.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "FREQUENCY": frequency, "FAILURE": failure}
    run = subprocess.run(["bash", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert run.returncode == exit_code, run.stdout + run.stderr
