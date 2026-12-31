"""#3463 task 8: k3s-lan gives Backstage its own addresses; every other cluster renders as before.

The base ApplicationSet carries a ``templatePatch`` that adds Helm parameters to Backstage only when the list
element supplies LAN addresses, which only ``platform/bootstrap-overlays/k3s-lan`` does. ``helm template``
renders the patch here because it runs the same Go template and sprig functions Argo CD does.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "platform/bootstrap"
LAN = ROOT / "platform/bootstrap-overlays/k3s-lan"
APP = ROOT / "platform/apps/backstage/backstage-application.yaml"
LAN_ARGOCD = ROOT / "infra/terraform/argocd/values-lan.yaml"

pytestmark = pytest.mark.skipif(not (shutil.which("helm") and shutil.which("kubectl")), reason="needs helm and kubectl")


def appset(directory: Path) -> dict:
    out = subprocess.run(["kubectl", "kustomize", str(directory)], check=True, capture_output=True, text=True).stdout
    (found,) = [
        d
        for d in yaml.safe_load_all(out)
        if d and d["kind"] == "ApplicationSet" and d["metadata"]["name"] == "platform-applications"
    ]
    return found


def element(directory: Path) -> dict:
    (found,) = appset(directory)["spec"]["generators"][0]["matrix"]["generators"][0]["list"]["elements"]
    return found


def render_patch(tmp_path: Path, directory: Path, app_name: str) -> dict:
    chart = tmp_path / "chart"
    (chart / "templates").mkdir(parents=True, exist_ok=True)
    (chart / "Chart.yaml").write_text("apiVersion: v2\nname: patch\nversion: 0.0.1\n")
    patch = appset(directory)["spec"]["templatePatch"]
    (chart / "templates/patch.yaml").write_text("{{- with .Values.params }}\n" + patch + "\n{{- end }}\n")
    values = tmp_path / "values.yaml"
    values.write_text(yaml.safe_dump({"params": {**element(directory), "metadata": {"name": app_name}}}))
    out = subprocess.run(
        ["helm", "template", str(chart), "-f", str(values)], check=True, capture_output=True, text=True
    ).stdout
    # Argo CD applies the result as a patch: it must be a mapping even when there is nothing to change.
    rendered = yaml.safe_load(out)
    assert isinstance(rendered, dict), f"the patch must render a mapping, got {rendered!r}"
    return rendered


def parameters(tmp_path: Path) -> dict[str, str]:
    patch = render_patch(tmp_path, LAN, "backstage")
    assert set(patch["spec"]) == {"source"}
    return {p["name"]: p["value"] for p in patch["spec"]["source"]["helm"]["parameters"]}


def aks_addresses(values: object, path: str = "") -> set[str]:
    if isinstance(values, dict):
        return {p for k, v in values.items() for p in aks_addresses(v, f"{path}.{k}" if path else k)}
    if isinstance(values, list):
        return {p for i, v in enumerate(values) for p in aks_addresses(v, f"{path}[{i}]")}
    return {path} if "platform.ufawkes.dev" in str(values) else set()


def test_the_default_render_gives_backstage_no_parameters(tmp_path: Path) -> None:
    assert element(BASE) == {"fawkesRevision": "HEAD"}
    assert render_patch(tmp_path, BASE, "backstage") == {}


def test_the_lan_overlay_changes_no_other_application(tmp_path: Path) -> None:
    assert render_patch(tmp_path, LAN, "prometheus") == {}


def test_the_lan_overlay_changes_nothing_but_the_list_element() -> None:
    base, lan = appset(BASE), appset(LAN)
    base["spec"]["generators"][0]["matrix"]["generators"][0] = None
    lan["spec"]["generators"][0]["matrix"]["generators"][0] = None
    assert base == lan


def test_every_aks_address_in_backstage_gets_a_lan_value(tmp_path: Path) -> None:
    values = yaml.safe_load(yaml.safe_load(APP.read_text())["spec"]["source"]["helm"]["values"])
    assert set(parameters(tmp_path)) == aks_addresses(values)


def test_the_lan_values_are_the_lan_addresses(tmp_path: Path) -> None:
    dex = yaml.safe_load(LAN_ARGOCD.read_text())["configs"]["cm"]["url"]
    url = "https://backstage.192.168.1.15.nip.io"
    assert parameters(tmp_path) == {
        "ingress.host": "backstage.192.168.1.15.nip.io",
        "backstage.appConfig.app.baseUrl": url,
        "backstage.appConfig.backend.baseUrl": url,
        "backstage.appConfig.backend.cors.origin": url,
        "backstage.appConfig.auth.providers.oidc.production.metadataUrl": f"{dex}/api/dex/.well-known/openid-configuration",
    }


def seed(tmp_path: Path, current_context: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run seed_applications with a stand-in kubectl that records what it is asked to apply."""
    log = tmp_path / "kubectl.log"
    stub = tmp_path / "kubectl"
    stub.write_text(
        f'#!/bin/sh\ncase "$*" in\n  "config current-context") {current_context};;\n  *) echo "$*" >> "{log}";;\nesac\n'
    )
    stub.chmod(0o755)
    proc = subprocess.run(
        ["bash", "-c", 'error_exit() { echo "$*" >&2; exit 1; }; source scripts/lib/argocd.sh; seed_applications'],
        cwd=ROOT,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "ROOT_DIR": str(ROOT)},
        capture_output=True,
        text=True,
        check=False,
    )
    return proc, log.read_text() if log.exists() else ""


@pytest.mark.parametrize(("context", "directory"), [("k3s-lan", LAN), ("fawkes-dev-aks", BASE)])
def test_seeding_applies_the_bootstrap_of_the_current_cluster(tmp_path: Path, context: str, directory: Path) -> None:
    proc, applied = seed(tmp_path, f"echo {context}")
    assert proc.returncode == 0, proc.stderr
    assert applied.strip() == f"apply -k {directory}"


def test_seeding_applies_nothing_when_the_cluster_is_unknown(tmp_path: Path) -> None:
    proc, applied = seed(tmp_path, "exit 1")
    assert proc.returncode != 0
    assert applied == ""
