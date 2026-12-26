"""Golden-path hosts, TLS and issuer come from the deployment's configuration (#3738, ADR-045).

The golden-paths ApplicationSet patches each service's Ingress. These tests take that patch, fill in its
placeholders the way Argo CD does, and render a sample service with Kustomize for each environment.
Plan: docs/ai-sdlc/golden-path-hostnames/plan.md.
"""

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "platform" / "deployment" / "values.yaml"
APPSET = ROOT / "platform" / "bootstrap" / "golden-paths-applicationset.yaml"
SKELETON = ROOT / "templates" / "python-service" / "gitops-skeleton"
SERVICE = "demo-fawkes-path"
PLACEHOLDER = re.compile(r"\{\{\s*\.([\w.]+)\s*\}\}")
OTHER_CONFIG = {"domain": {"base": "example.test", "tlsIssuer": "other-issuer"}}

needs_kubectl = pytest.mark.skipif(not shutil.which("kubectl"), reason="kubectl renders the kustomization")


def _config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG.read_text())


def _generators(generators: list[dict]) -> list[dict]:
    """Every git and list generator, with nested matrices flattened."""
    flat: list[dict] = []
    for gen in generators:
        flat += _generators(gen["matrix"]["generators"]) if "matrix" in gen else [gen]
    return flat


def _appset_spec() -> dict[str, Any]:
    return yaml.safe_load(APPSET.read_text())["spec"]


def _fill(text: str, params: dict[str, Any]) -> str:
    """Replace each {{ .a.b }}; an unknown name is a KeyError, like the ApplicationSet's missingkey=error."""

    def value(match: re.Match[str]) -> str:
        found: Any = params
        for key in match.group(1).split("."):
            found = found[key]
        return str(found)

    filled = PLACEHOLDER.sub(value, text)
    assert "{{" not in filled, f"placeholder this test cannot fill: {filled}"
    return filled


def _sample_ingress(name: str = SERVICE) -> dict[str, Any]:
    return {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "Ingress",
        "metadata": {"name": name, "annotations": {"nginx.ingress.kubernetes.io/ssl-redirect": "true"}},
        "spec": {
            "ingressClassName": "nginx",
            "rules": [
                {
                    "host": f"{name}.invalid",
                    "http": {
                        "paths": [
                            {
                                "path": "/",
                                "pathType": "Prefix",
                                "backend": {"service": {"name": name, "port": {"number": 80}}},
                            }
                        ]
                    },
                }
            ],
        },
    }


def _patched(folder: Path, resource: str, env: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """What Argo CD applies: the resource, with the ApplicationSet's patches on top."""
    patches = _appset_spec()["template"]["spec"]["source"].get("kustomize", {}).get("patches", [])
    params = {"name": SERVICE, "env": env, **config}
    filled = [
        {"target": {k: _fill(v, params) for k, v in p["target"].items()}, "patch": _fill(p["patch"], params)}
        for p in patches
    ]
    (folder / "kustomization.yaml").write_text(yaml.safe_dump({"resources": [resource], "patches": filled}))
    result = subprocess.run(["kubectl", "kustomize", str(folder)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def _render(folder: Path, env: str, config: dict[str, Any], ingress: dict[str, Any]) -> dict[str, Any]:
    (folder / "ingress.yaml").write_text(yaml.safe_dump(ingress))
    return _patched(folder, "ingress.yaml", env, config)[0]


def _scaffold(folder: Path) -> None:
    """The GitOps repo the Python template creates, with the scaffolder's values filled in."""
    values = {"name": SERVICE, "owner": "demo-org", "port": "8000"}
    for source in SKELETON.rglob("*.yaml"):
        target = folder / source.relative_to(SKELETON)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(re.sub(r"\$\{\{\s*values\.(\w+)\s*\}\}", lambda m: values[m.group(1)], source.read_text()))


def _assert_host_and_tls(ingress: dict[str, Any], host: str, issuer: str) -> None:
    hosts = [rule["host"] for rule in ingress["spec"]["rules"]]
    tls = ingress["spec"].get("tls")
    assert tls, f"Ingress for {hosts} has no TLS"
    assert hosts == [host]
    assert [h for entry in tls for h in entry["hosts"]] == [host]
    assert all(entry["secretName"] for entry in tls)
    assert ingress["metadata"]["annotations"]["cert-manager.io/cluster-issuer"] == issuer


def test_the_applicationset_reads_the_deployment_config() -> None:
    gits = [g["git"] for g in _generators(_appset_spec()["generators"]) if "git" in g]
    files = {f["path"]: g for g in gits for f in g["files"]}
    path = str(CONFIG.relative_to(ROOT))
    assert path in files, f"no generator reads {path}"
    services = files["platform/apps/golden-paths/*/config.yaml"]
    # Without a prefix both git generators set `path`, and one overwrites the other.
    assert files[path]["pathParamPrefix"] == "deployment"
    assert (files[path]["repoURL"], files[path]["revision"]) == (services["repoURL"], services["revision"])


@needs_kubectl
@pytest.mark.parametrize("env", ["staging", "prod"])
def test_each_environment_gets_its_configured_host_and_tls(tmp_path: Path, env: str) -> None:
    ingress = _render(tmp_path, env, _config(), _sample_ingress())
    domain = _config()["domain"]
    _assert_host_and_tls(ingress, f"{SERVICE}-{env}.apps.{domain['base']}", domain["tlsIssuer"])


@needs_kubectl
def test_only_the_config_decides_the_domain_and_issuer(tmp_path: Path) -> None:
    ingress = _render(tmp_path, "prod", OTHER_CONFIG, _sample_ingress())
    _assert_host_and_tls(ingress, f"{SERVICE}-prod.apps.example.test", "other-issuer")
    assert _config()["domain"]["base"] not in APPSET.read_text()


@needs_kubectl
def test_an_ingress_the_patch_does_not_reach_is_caught(tmp_path: Path) -> None:
    """Guards the check itself: an Ingress without TLS must fail it."""
    ingress = _render(tmp_path, "prod", _config(), _sample_ingress("another-name"))
    with pytest.raises(AssertionError, match="has no TLS"):
        _assert_host_and_tls(ingress, "another-name.invalid", "any")


@needs_kubectl
@pytest.mark.parametrize(("env", "overlay"), [("staging", "beta"), ("prod", "prod")])
def test_a_scaffolded_python_service_gets_the_configured_host_and_tls(tmp_path: Path, env: str, overlay: str) -> None:
    _scaffold(tmp_path / "repo")
    (tmp_path / "argocd").mkdir()
    docs = _patched(tmp_path / "argocd", f"../repo/overlays/{overlay}", env, _config())
    ingresses = [doc for doc in docs if doc["kind"] == "Ingress"]
    assert len(ingresses) == 1, f"expected one Ingress, found {len(ingresses)}"
    ingress = ingresses[0]
    domain = _config()["domain"]
    _assert_host_and_tls(ingress, f"{SERVICE}-{env}.apps.{domain['base']}", domain["tlsIssuer"])
    assert ingress["metadata"]["namespace"] == env
    assert {"app", "version", "component", "managed-by"} <= set(ingress["metadata"]["labels"])
    backend = ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]
    services = {doc["metadata"]["name"]: doc for doc in docs if doc["kind"] == "Service"}
    assert backend["port"]["number"] in [port["port"] for port in services[backend["name"]]["spec"]["ports"]]
