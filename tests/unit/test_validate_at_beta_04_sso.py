"""scripts/validate-at-beta-04-sso.sh against stub kubectl/curl shaped like fawkes-dev-aks (#3052, AC-BETA-04).

Since #3790 Backstage's only sign-in provider is oidc (Dex), so its checks are the oidc start and callback routes, the
oidc provider in its app-config, and the two Secrets sign-in reads (#3463). A Secret is checked for its key without
its value ever reaching the script.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/validate-at-beta-04-sso.sh"

DEX = """connectors:
  - type: github
    id: github
    config:
      orgs:
        - name: uFawkes
          teams: [developers, approvers]
"""
# The live argocd-rbac-cm policy.csv on 2026-12-19.
POLICY = """g, uFawkes:developers, role:developer
g, uFawkes:approvers, role:approver
p, role:developer, applications, get, */*, allow
p, role:developer, applications, sync, golden-paths/*, allow
p, role:developer, applications, sync, golden-paths-staging/*, allow
g, role:approver, role:developer
p, role:approver, applications, sync, */*, allow
p, role:approver, applications, sync, golden-paths-prod/*, allow
"""

KUBECTL = r"""#!/usr/bin/env bash
a="$*"
case "$a" in
  *cluster-info*) exit 0 ;;
  *"get deployment"*dex*) exit 0 ;;
  *argocd-cm*admin*) echo false ;;
  *argocd-cm*) cat "$FX/dex.config" ;;
  *argocd-rbac-cm*) cat "$FX/policy.csv" ;;
  *"get ingress -n argocd"*) echo "argocd.example" ;;
  *"get ingress -n monitoring"*) echo "grafana.example" ;;
  *"get ingress -n fawkes"*) printf 'backstage backstage.example\ngithub-push-listener-tls hooks.example\n' ;;
  *"get configmap -n monitoring"*) echo "[auth.github]" ;;
  *"get configmap -n fawkes"*) cat "$FX/backstage-cm.json" ;;
  *"get secret"*)
    # Only a template that prints "set" may read a sign-in Secret; anything else would see its value.
    for s in backstage-dex-oauth backstage-session; do
      if [[ "$a" == *"get secret $s "* ]]; then
        [[ "$a" == *go-template* && "$a" == *'}}set{{'* ]] || { echo "$SECRET_VALUE"; exit 0; }
        [[ -f "$FX/secret-$s" ]] && echo set
        exit 0
      fi
    done ;;
esac
exit 0
"""
# The app-config the Backstage chart renders into its ConfigMap (platform/apps/backstage/backstage-application.yaml).
BACKSTAGE_CONFIG = """auth:
  environment: production
  providers:
    oidc:
      production:
        metadataUrl: https://argocd.example/api/dex/.well-known/openid-configuration
        clientId: backstage
        clientSecret: ${AUTH_DEX_CLIENT_SECRET}
"""
WITHOUT_OIDC = """auth:
  environment: production
  providers:
    github:
      production:
        clientId: ${AUTH_GITHUB_CLIENT_ID}
"""
# The Secrets and keys sign-in reads, as backstage-application.yaml wires them.
SIGN_IN_SECRETS = {"backstage-dex-oauth": "clientSecret", "backstage-session": "AUTH_SESSION_SECRET"}
SECRET_VALUE = "c2VjcmV0LXZhbHVl"
# Argo CD redirects to sign-in with 303; Dex answers 400 to a callback without state.
CURL = r"""#!/usr/bin/env bash
case "$*" in
  *argocd.example/auth/login*) echo 303 ;;
  *argocd.example/api/dex/callback*) echo 400 ;;
  *grafana.example/login*) echo 200 ;;
  *"backstage.example/api/auth/oidc/start?env=production"*) echo 302 ;;
  *backstage.example/api/auth/oidc/handler/frame*) echo 200 ;;
  *backstage.example/api/catalog/entities*) echo 401 ;;
  *) echo 404 ;;
esac
echo "curl $*" >> "$FX/curl.log"
"""


def run(
    tmp_path: Path,
    dex: str = DEX,
    policy: str = POLICY,
    backstage: str = BACKSTAGE_CONFIG,
    secrets: tuple[str, ...] = tuple(SIGN_IN_SECRETS),
) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("kubectl", KUBECTL), ("curl", CURL)):
        p = bin_dir / name
        p.write_text(body)
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    fx = tmp_path / "fx"
    fx.mkdir()
    (fx / "dex.config").write_text(dex)
    (fx / "policy.csv").write_text(policy)
    cm = {"items": [{"data": {"app-config-from-configmap.yaml": backstage}}]}
    (fx / "backstage-cm.json").write_text(json.dumps(cm))
    for name in secrets:
        (fx / f"secret-{name}").write_text("")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FX": str(fx), "SECRET_VALUE": SECRET_VALUE}
    return subprocess.run(
        ["bash", str(SCRIPT), "-r", str(tmp_path / "report.json")],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        check=False,
    )


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq missing")
def test_the_live_aks_setup_passes(tmp_path: Path) -> None:
    r = run(tmp_path)
    assert r.returncode == 0, r.stdout[-2500:]


def test_a_cluster_without_the_github_connector_fails(tmp_path: Path) -> None:
    r = run(tmp_path, dex="connectors: []\n")
    assert r.returncode == 1
    assert "[\u2717]\x1b[0m ArgoCD GitHub Connector" in r.stdout


def test_developers_who_can_sync_everything_fail_the_prod_gate(tmp_path: Path) -> None:
    bad = POLICY + "p, role:developer, applications, sync, */*, allow\n"
    r = run(tmp_path, policy=bad)
    assert r.returncode == 1
    assert "[\u2717]\x1b[0m ArgoCD Production Gate" in r.stdout


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq missing")
def test_backstage_is_checked_on_its_oidc_routes_not_github(tmp_path: Path) -> None:
    r = run(tmp_path)
    assert r.returncode == 0, r.stdout[-2500:]
    for name in ("Backstage OIDC Provider", "Backstage OIDC Auth Start", "Backstage OIDC Callback"):
        assert f"[\u2713]\x1b[0m {name}" in r.stdout, r.stdout[-2500:]
    calls = (tmp_path / "fx" / "curl.log").read_text()
    assert "/api/auth/oidc/start?env=production" in calls
    assert "/api/auth/oidc/handler/frame" in calls
    assert "/api/auth/github" not in calls


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq missing")
def test_a_backstage_config_without_oidc_fails(tmp_path: Path) -> None:
    r = run(tmp_path, backstage=WITHOUT_OIDC)
    assert r.returncode == 1
    assert "[\u2717]\x1b[0m Backstage OIDC Provider" in r.stdout


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq missing")
@pytest.mark.parametrize("missing", sorted(SIGN_IN_SECRETS))
def test_a_missing_sign_in_secret_fails_and_no_value_is_printed(tmp_path: Path, missing: str) -> None:
    r = run(tmp_path, secrets=tuple(s for s in SIGN_IN_SECRETS if s != missing))
    assert r.returncode == 1
    assert f"{missing}" in r.stdout
    assert "[\u2717]\x1b[0m Backstage Sign-in Secrets" in r.stdout
    assert SECRET_VALUE not in r.stdout + r.stderr + (tmp_path / "report.json").read_text()
