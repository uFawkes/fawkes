"""The per-node collector runs on Spot nodes, so their logs and telemetry are not lost (#2511)."""

from pathlib import Path

import yaml

APP = Path(__file__).resolve().parents[2] / "platform/apps/opentelemetry/otel-collector-application.yaml"
# AKS adds this taint to every Spot pool; infra/azure/main.tf declares the same one.
SPOT_TAINT = {"key": "kubernetes.azure.com/scalesetpriority", "value": "spot", "effect": "NoSchedule"}


def _tolerates(toleration: dict[str, str], taint: dict[str, str]) -> bool:
    """Kubernetes' matching rule: an empty key or effect matches any, and Exists ignores the value."""
    exists = toleration.get("operator", "Equal") == "Exists"
    return (
        toleration.get("effect") in (None, "", taint["effect"])
        and (toleration.get("key") == taint["key"] or (exists and not toleration.get("key")))
        and (exists or toleration.get("value") == taint["value"])
    )


def test_agent_tolerates_the_spot_taint() -> None:
    """Without this, the DaemonSet skips Spot nodes and nothing reports the gap."""
    values = yaml.safe_load(yaml.safe_load(APP.read_text())["spec"]["source"]["helm"]["values"])
    assert any(_tolerates(t, SPOT_TAINT) for t in values["tolerations"]), values["tolerations"]
