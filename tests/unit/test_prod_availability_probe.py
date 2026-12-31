"""A small probe gives the production availability rules traffic; canary traffic stays staging-only (#3031).

The probe is a CronJob in the grafana-dashboards directory, which an existing Argo CD Application already syncs.
It sends requests to each golden path's production host through the ingress-nginx controller, so they are
counted in nginx_ingress_controller_requests with exported_namespace="prod", which dora.yml reads.
Plan: docs/ai-sdlc/production-elite-delivery/plan.md.
"""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "platform" / "apps" / "grafana-dashboards"
APPSET = ROOT / "platform" / "bootstrap" / "golden-paths-applicationset.yaml"
CONFIG = ROOT / "platform" / "deployment" / "values.yaml"
GOLDEN_PATHS = ROOT / "platform" / "apps" / "golden-paths"
INGRESS_APP = ROOT / "platform" / "apps" / "ingress-nginx" / "ingress-nginx-application.yaml"
DORA_RULES = ROOT / "platform" / "apps" / "prometheus" / "rules" / "dora.yml"
PROBE = "prod-availability-probe"
PLACEHOLDER = re.compile(r"\{\{\s*\.([\w.]+)\s*\}\}")

needs_kubectl = pytest.mark.skipif(not shutil.which("kubectl"), reason="kubectl renders the kustomization")
needs_sh = pytest.mark.skipif(not shutil.which("sh"), reason="sh runs the probe's script")


def _render() -> dict[tuple[str, str], dict[str, Any]]:
    kubectl = shutil.which("kubectl")
    assert kubectl
    built = subprocess.run([kubectl, "kustomize", str(FOLDER)], capture_output=True, text=True, check=True)
    return {(d["kind"], d["metadata"]["name"]): d for d in yaml.safe_load_all(built.stdout) if d}


def _cronjob() -> dict[str, Any]:
    docs = _render()
    assert ("CronJob", PROBE) in docs, f"no CronJob {PROBE} in the rendered {FOLDER.relative_to(ROOT)}"
    return docs[("CronJob", PROBE)]


def _container(cron: dict[str, Any]) -> dict[str, Any]:
    containers = cron["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"]
    assert len(containers) == 1
    return containers[0]


def _env(cron: dict[str, Any]) -> dict[str, str]:
    return {e["name"]: e["value"] for e in _container(cron).get("env", [])}


def _environments() -> dict[str, dict[str, str]]:
    """The golden-paths ApplicationSet's list elements, by environment name."""

    def walk(generators: list[dict]) -> list[dict]:
        found: list[dict] = []
        for gen in generators:
            if "matrix" in gen:
                found += walk(gen["matrix"]["generators"])
            elif "list" in gen:
                found += gen["list"]["elements"]
        return found

    spec = yaml.safe_load(APPSET.read_text())["spec"]
    return {e["env"]: e for e in walk(spec["generators"])}


def _host_template() -> str:
    """The host the ApplicationSet writes into each service's Ingress."""
    spec = yaml.safe_load(APPSET.read_text())["spec"]
    patch = spec["template"]["spec"]["source"]["kustomize"]["patches"][0]["patch"]
    # Not YAML until Argo CD fills it in, so read the value as text.
    found = re.search(r"path: /spec/rules/0/host\n\s+value: (.+)\n", patch)
    assert found, "the ApplicationSet no longer sets the Ingress host"
    return found.group(1).strip()


def _host(name: str, env: str) -> str:
    params = {"name": name, "env": env, **yaml.safe_load(CONFIG.read_text())}

    def value(match: re.Match[str]) -> str:
        found: Any = params
        for key in match.group(1).split("."):
            found = found[key]
        return str(found)

    return PLACEHOLDER.sub(value, _host_template())


def _golden_paths() -> list[str]:
    return sorted(yaml.safe_load(p.read_text())["name"] for p in GOLDEN_PATHS.glob("*/config.yaml"))


def _controller_address() -> str:
    """The controller Service the ingress-nginx chart creates: <release>-controller in the Application's namespace."""
    app = yaml.safe_load(INGRESS_APP.read_text())
    release = app["spec"]["source"]["helm"].get("releaseName", app["metadata"]["name"])
    return f"{release}-controller.{app['spec']['destination']['namespace']}.svc.cluster.local"


def _run_probe(cron: dict[str, Any], tmp_path: Path, answer: str) -> tuple[int, list[list[str]]]:
    """Run the probe's own script with a stand-in curl that records its arguments and answers with `answer`."""
    bin_dir = tmp_path / answer / "bin"
    bin_dir.mkdir(parents=True)
    log = tmp_path / answer / "calls"
    fake = bin_dir / "curl"
    fake.write_text(f'#!/bin/sh\nprintf "%s\\0" "$@" >> "{log}"\necho >> "{log}"\nprintf {answer}\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    container = _container(cron)
    command = container["command"] + container.get("args", [])
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", **_env(cron)}
    result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    calls = [line.split("\0")[:-1] for line in log.read_text().splitlines() if line] if log.exists() else []
    return result.returncode, calls


@needs_kubectl
def test_the_probe_is_rendered_by_an_already_synced_directory() -> None:
    """No new Argo CD Application: path-based-applications already syncs grafana-dashboards into monitoring."""
    appset = (ROOT / "platform" / "bootstrap" / "path-based-applications.yaml").read_text()
    assert "platform/apps/grafana-dashboards/grafana-dashboards-application.yaml" in appset
    app = yaml.safe_load((FOLDER / "grafana-dashboards-application.yaml").read_text())
    assert app["spec"]["source"]["path"] == "platform/apps/grafana-dashboards"
    cron = _cronjob()
    assert cron["metadata"]["namespace"] == app["spec"]["destination"]["namespace"]


@needs_kubectl
def test_the_probe_targets_every_golden_path_in_prod_and_nothing_in_staging() -> None:
    hosts = _env(_cronjob())["PROBE_HOSTS"].split()
    assert sorted(hosts) == sorted(_host(name, "prod") for name in _golden_paths())
    staging = {_host(name, "staging") for name in _golden_paths()}
    assert not staging & set(hosts)
    assert not [h for h in hosts if "canary" in h or "staging" in h]


@needs_kubectl
def test_the_prod_hosts_belong_to_the_prod_namespace_the_rule_reads() -> None:
    """Requests to a -prod host reach the Ingress in namespace prod, which dora.yml reads as exported_namespace."""
    assert _environments()["prod"]["namespace"] == "prod"
    rules = {r.get("record"): r["expr"] for g in yaml.safe_load(DORA_RULES.read_text())["groups"] for r in g["rules"]}
    expr = rules["dora:availability:ratio30d_by_service"]
    assert "nginx_ingress_controller_requests" in expr
    assert 'exported_namespace="prod"' in expr
    assert "staging" not in expr


@needs_kubectl
@needs_sh
def test_each_request_goes_through_the_ingress_controller_over_https(tmp_path: Path) -> None:
    """Only requests nginx proxies to a backend are counted; a plain-HTTP one is redirected and left out."""
    cron = _cronjob()
    code, calls = _run_probe(cron, tmp_path, "200")
    assert code == 0
    prod = sorted(_host(name, "prod") for name in _golden_paths())
    assert len(calls) == len(prod)
    controller = _controller_address()
    for host, args in zip(prod, sorted(calls, key=lambda a: a[-1]), strict=True):
        assert args[-1].startswith(f"https://{host}/")
        assert f"{host}:443:{controller}:443" in args
        assert "-k" not in args and "--insecure" not in args


@needs_kubectl
@needs_sh
def test_the_probe_fails_only_when_nothing_answers(tmp_path: Path) -> None:
    """Error codes are the availability rule's business; a run where no request got any answer is the probe's."""
    cron = _cronjob()
    assert _run_probe(cron, tmp_path, "503")[0] == 0
    assert _run_probe(cron, tmp_path, "000")[0] != 0


@needs_kubectl
def test_the_probe_is_small_and_hardened() -> None:
    cron = _cronjob()
    spec = cron["spec"]
    assert spec["concurrencyPolicy"] == "Forbid"
    job = spec["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 0
    assert job["activeDeadlineSeconds"] <= 300
    pod = job["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert pod["securityContext"]["runAsNonRoot"] is True
    # Trivy KSV-0020 and KSV-0021 (owner, 30 Dec 2026): a user and group above 10000, so no host account matches.
    assert pod["securityContext"]["runAsUser"] > 10000
    assert pod["securityContext"]["runAsGroup"] > 10000
    container = _container(cron)
    assert re.search(r":[\w.]+@sha256:[0-9a-f]{64}$", container["image"]), "pin the image by tag and digest"
    assert set(container["resources"]["limits"]) == {"cpu", "memory"}
    hardening = container["securityContext"]
    assert hardening["allowPrivilegeEscalation"] is False
    assert hardening["readOnlyRootFilesystem"] is True
    assert hardening["capabilities"]["drop"] == ["ALL"]
    for labels in (cron["metadata"]["labels"], job["template"]["metadata"]["labels"]):
        assert {"app", "version", "component", "managed-by"} <= set(labels)
        assert labels["managed-by"] == "fawkes"
