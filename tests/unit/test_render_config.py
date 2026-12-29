"""The renderer writes this deployment's hosts into platform/ from fawkes.config.yaml (#3078, ADR-045).

First slice: the platform-endpoints ConfigMap and the Tekton webhook Ingress. This deployment's config renders
both files byte for byte as committed; another domain changes only its host lines; an invalid config writes
nothing. Second slice: the webhook Ingress allowlist comes from gitHost.kind. Third slice: the Backstage and
Grafana hosts (their Ingress and the URLs each app serves itself at) come from domain.base. Fourth slice: the
Argo CD host and the Dex URLs (Dex runs inside Argo CD) come from domain.base too. Fifth slice: the Backstage,
Grafana and Argo CD Ingress issuer comes from domain.tlsIssuer, like the webhook's. The renderer
validates with check-jsonschema first; without it these tests skip.
Plan: docs/ai-sdlc/deployment-config/plan.md.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "render-config.py"
CONFIG = ROOT / "fawkes.config.yaml"
ENDPOINTS = Path("platform/apps/backstage/platform-endpoints.yaml")
TEKTON = Path("platform/apps/tekton/eventlistener-github-skeleton.yaml")
BACKSTAGE = Path("platform/apps/backstage/backstage-application.yaml")
GRAFANA = Path("platform/apps/prometheus/prometheus-application.yaml")
ARGOCD = Path("infra/azure-argocd/values-aks.yaml")
FILES = (ENDPOINTS, TEKTON, BACKSTAGE, GRAFANA, ARGOCD)
UNCHANGED: dict[str, list[tuple[str, str]]] = {str(rel): [] for rel in FILES}

pytestmark = pytest.mark.skipif(shutil.which("check-jsonschema") is None, reason="check-jsonschema not installed")


def _render(tmp_path: Path, changes: dict[str, Any]) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Copy the rendered manifests into a scratch tree and render a config with `changes` (dotted keys) into it."""
    out = tmp_path / "out"
    for rel in FILES:
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, out / rel)
    cfg = yaml.safe_load(CONFIG.read_text())
    for dotted, value in changes.items():
        *parents, leaf = dotted.split(".")
        node = cfg
        for key in parents:
            node = node[key]
        node[leaf] = value
    path = tmp_path / "fawkes.config.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    cmd = [sys.executable, str(SCRIPT), str(path), "--root", str(out)]
    return subprocess.run(cmd, capture_output=True, text=True, check=False), out


def _changed(out: Path) -> dict[str, list[tuple[str, str]]]:
    """Each file under `out`, mapped to the (old, new) lines that differ from the committed file."""
    files = sorted(p.relative_to(out) for p in out.rglob("*") if p.is_file())
    assert files == sorted(FILES), files
    result = {}
    for rel in files:
        old, new = (ROOT / rel).read_text().splitlines(), (out / rel).read_text().splitlines()
        assert len(old) == len(new), rel
        result[str(rel)] = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    return result


def test_this_deployment_renders_the_committed_files(tmp_path: Path) -> None:
    proc, out = _render(tmp_path, {})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for rel in FILES:
        assert (out / rel).read_bytes() == (ROOT / rel).read_bytes(), rel
    again = subprocess.run([sys.executable, str(SCRIPT), str(CONFIG), "--root", str(out)], check=False)
    assert again.returncode == 0
    assert _changed(out) == UNCHANGED


OLD = "platform.ufawkes.dev"
ISSUER = "    cert-manager.io/cluster-issuer: "
SECOND = [
    (
        "second-domain",
        {"domain.base": "example.org"},
        {
            str(ENDPOINTS): [(f"  tekton-webhook-url: https://hooks.{OLD}/tekton-webhook", "example.org")],
            str(TEKTON): [
                (
                    f"# https://hooks.{OLD}/tekton-webhook (#3055, owner decision 2026-12-13). It replaced",
                    "example.org",
                ),
                (f"        - hooks.{OLD}", "example.org"),
                (f"    - host: hooks.{OLD}", "example.org"),
            ],
            str(BACKSTAGE): [
                (f"              baseUrl: https://backstage.{OLD}", "example.org"),
                (
                    f"                    metadataUrl: https://argocd.{OLD}/api/dex/.well-known/openid-configuration",
                    "example.org",
                ),
                (f"              baseUrl: https://backstage.{OLD}", "example.org"),
                (f"                origin: https://backstage.{OLD}", "example.org"),
                (f"          host: backstage.{OLD}", "example.org"),
            ],
            str(GRAFANA): [
                (f"              - grafana.{OLD}", "example.org"),
                (f"                  - grafana.{OLD}", "example.org"),
                (f"              root_url: https://grafana.{OLD}", "example.org"),
                (f"              auth_url: https://argocd.{OLD}/api/dex/auth", "example.org"),
                (f"              token_url: https://argocd.{OLD}/api/dex/token", "example.org"),
                (f"              api_url: https://argocd.{OLD}/api/dex/userinfo", "example.org"),
            ],
            str(ARGOCD): [
                (f"  domain: argocd.{OLD}", "example.org"),
                (f"      - argocd.{OLD}", "example.org"),
                (f"    url: https://argocd.{OLD}", "example.org"),
                (f"            - https://grafana.{OLD}/login/generic_oauth", "example.org"),
                (f"            - https://backstage.{OLD}/api/auth/oidc/handler/frame", "example.org"),
            ],
        },
    ),
    (
        "second-issuer",
        {"domain.tlsIssuer": "letsencrypt-staging"},
        {
            str(ENDPOINTS): [],
            str(TEKTON): [(ISSUER + "letsencrypt-prod", "letsencrypt-staging")],
            str(BACKSTAGE): [("        " + ISSUER + "letsencrypt-prod", "letsencrypt-staging")],
            str(GRAFANA): [("          " + ISSUER + "letsencrypt-prod", "letsencrypt-staging")],
            str(ARGOCD): [("  " + ISSUER + "letsencrypt-prod", "letsencrypt-staging")],
        },
    ),
]


@pytest.mark.parametrize(("changes", "expected"), [s[1:] for s in SECOND], ids=[s[0] for s in SECOND])
def test_another_config_changes_only_its_values(
    tmp_path: Path, changes: dict[str, Any], expected: dict[str, list[tuple[str, str]]]
) -> None:
    proc, out = _render(tmp_path, changes)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    old_value = OLD if "domain.base" in changes else "letsencrypt-prod"
    want = {f: [(line, line.replace(old_value, new)) for line, new in pairs] for f, pairs in expected.items()}
    assert _changed(out) == want


def test_an_invalid_config_renders_nothing(tmp_path: Path) -> None:
    proc, out = _render(tmp_path, {"domain.base": "https://example.org"})
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "$.domain.base" in proc.stdout
    assert _changed(out) == UNCHANGED


ALLOW = '    nginx.ingress.kubernetes.io/whitelist-source-range: "'


def test_the_webhook_allowlist_comes_from_the_git_host_kind(tmp_path: Path) -> None:
    """A drifted allowlist is put back to the ranges for gitHost.kind, and nothing else changes (#3078)."""
    committed = next(line for line in (ROOT / TEKTON).read_text().splitlines() if line.startswith(ALLOW))
    out = tmp_path / "out"
    for rel in FILES:
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, out / rel)
    drifted = (out / TEKTON).read_text().replace(committed, ALLOW + '0.0.0.0/0"')
    (out / TEKTON).write_text(drifted)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(CONFIG), "--root", str(out)], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert _changed(out) == UNCHANGED


def test_every_git_host_kind_the_schema_accepts_has_ranges() -> None:
    """When #3079 adds a kind to the schema, the renderer must know its webhook ranges too."""
    schema = json.loads((ROOT / "schemas" / "fawkes-config.v1alpha1.schema.json").read_text())
    kinds = schema["properties"]["gitHost"]["properties"]["kind"]["enum"]
    spec = importlib.util.spec_from_file_location("render_config", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert sorted(module.WEBHOOK_RANGES) == sorted(kinds)


BUILD_LINES = ("name: multi-arch", "taskRunSpecs:", "pipelineTaskName: build-")


def _architectures(tmp_path: Path, architectures: list[str]) -> tuple[subprocess.CompletedProcess[str], Path]:
    return _render(tmp_path, {"cluster": {"architectures": architectures}})


@pytest.mark.parametrize("only", ["amd64", "arm64"])
def test_a_single_architecture_cluster_builds_only_its_own(tmp_path: Path, only: str) -> None:
    """A build that waits for a node the cluster does not have times out (#3506)."""
    proc, out = _architectures(tmp_path, [only])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (out / TEKTON).read_text()
    for line in BUILD_LINES:
        assert line not in text
    # The admission policy and everything around the removed lines stay.
    assert "kind: ValidatingAdmissionPolicy" in text
    assert text.count("kind: TriggerTemplate") == (ROOT / TEKTON).read_text().count("kind: TriggerTemplate")
    for doc in yaml.safe_load_all(text):
        if doc and doc["kind"] == "TriggerTemplate":
            spec = doc["spec"]["resourcetemplates"][0]["spec"]
            assert "taskRunSpecs" not in spec
            assert spec["pipelineRef"] == {"name": "python-fawkes-path-pipeline"}


def test_a_cluster_that_gains_the_second_architecture_gets_the_committed_file_back(tmp_path: Path) -> None:
    proc, out = _architectures(tmp_path, ["arm64"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out / TEKTON).read_bytes() != (ROOT / TEKTON).read_bytes()
    cfg = tmp_path / "both.yaml"
    cfg.write_text(CONFIG.read_text() + "cluster:\n  architectures: [arm64, amd64]\n")
    cmd = [sys.executable, str(SCRIPT), str(cfg), "--root", str(out)]
    assert subprocess.run(cmd, check=False).returncode == 0
    assert (out / TEKTON).read_bytes() == (ROOT / TEKTON).read_bytes()


def test_a_hand_edited_build_block_stops_the_render(tmp_path: Path) -> None:
    out = tmp_path / "out"
    for rel in FILES:
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, out / rel)
    drifted = (out / TEKTON).read_text().replace("value: arm64\n", "value: anything\n", 1)
    (out / TEKTON).write_text(drifted)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(CONFIG), "--root", str(out)], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert (out / TEKTON).read_text() == drifted


@pytest.mark.parametrize("bad", [[], ["ppc64le"], ["amd64", "amd64"]], ids=["empty", "unknown", "twice"])
def test_architectures_the_builds_cannot_use_are_refused(tmp_path: Path, bad: list[str]) -> None:
    proc, out = _architectures(tmp_path, bad)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "$.cluster.architectures" in proc.stdout
    assert _changed(out) == UNCHANGED
