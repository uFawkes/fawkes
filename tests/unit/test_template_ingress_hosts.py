"""No service template ships an Ingress for a domain nobody owns (#3738).

A scaffolded service gets its real host from the deployment's configuration (ADR-045), so a template's own
Ingress uses `.invalid`, which is reserved and never resolves.
Plan: docs/ai-sdlc/golden-path-hostnames/plan.md.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _ingresses() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for path in sorted((ROOT / "templates").glob("*-service/**/*.yaml")):
        text = path.read_text()
        if "kind: Ingress" not in text:
            continue
        for doc in yaml.safe_load_all(text):
            if isinstance(doc, dict) and doc.get("kind") == "Ingress":
                found[str(path.relative_to(ROOT))] = doc
    return found


INGRESSES = _ingresses()


def test_the_scan_finds_each_service_templates_ingress() -> None:
    """Guards the scan: if it finds nothing, the check below proves nothing."""
    assert {
        f"templates/{name}/skeleton/k8s/ingress.yaml" for name in ("python-service", "java-service", "nodejs-service")
    } <= set(INGRESSES)


@pytest.mark.parametrize("where", INGRESSES)
def test_a_template_ingress_uses_only_reserved_hosts(where: str) -> None:
    spec = INGRESSES[where]["spec"]
    hosts = [rule["host"] for rule in spec["rules"]] + [h for entry in spec.get("tls", []) for h in entry["hosts"]]
    assert hosts
    wrong = [host for host in hosts if not host.endswith(".invalid")]
    assert not wrong, f"{where}: {wrong} must end in .invalid; the deployment's configuration sets the real host"
