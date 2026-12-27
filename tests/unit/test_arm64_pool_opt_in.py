"""Workloads allowed on the tainted arm64 node pool of fawkes-dev-aks (#3506, step 5b)."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COLLECTOR = ROOT / "platform/apps/opentelemetry/otel-collector-application.yaml"
SERVICES = {
    "dora-metrics": "platform/apps/dora-metrics/deployment.yaml",
    "space-metrics": "platform/apps/space-metrics/deployment.yaml",
    "smart-alerting": "services/smart-alerting/k8s/deployment.yaml",
}
# infra/azure/main.tf puts this taint and label on the pool.
TOLERATION = {"key": "fawkes.io/arch", "operator": "Equal", "value": "arm64", "effect": "NoSchedule"}
ON_ARM64_POOL = {"matchExpressions": [{"key": "nodepool-type", "operator": "In", "values": ["arm64"]}]}


def deployment_spec(name: str) -> dict:
    docs = yaml.safe_load_all((ROOT / SERVICES[name]).read_text())
    return next(d["spec"] for d in docs if d and d["kind"] == "Deployment")


@pytest.mark.parametrize("name", SERVICES)
def test_service_tolerates_the_arm64_pool(name: str) -> None:
    assert TOLERATION in deployment_spec(name)["template"]["spec"].get("tolerations", [])


@pytest.mark.parametrize("name", SERVICES)
def test_service_prefers_but_does_not_require_the_arm64_pool(name: str) -> None:
    """Clusters without the pool, such as k3s-lan, must still schedule the service."""
    affinity = deployment_spec(name)["template"]["spec"].get("affinity", {}).get("nodeAffinity", {})
    preferred = [t["preference"] for t in affinity.get("preferredDuringSchedulingIgnoredDuringExecution", [])]
    assert ON_ARM64_POOL in preferred
    assert "requiredDuringSchedulingIgnoredDuringExecution" not in affinity


@pytest.mark.parametrize("name", ["space-metrics", "smart-alerting"])
def test_replicas_prefer_different_nodes(name: str) -> None:
    """The pool has one node, so without this the preference could put both replicas on it.

    Only replicas of one revision count: otherwise the outgoing pod on the arm64 node pushes the
    next rollout's pods off it.
    """
    spec = deployment_spec(name)
    anti = spec["template"]["spec"].get("affinity", {}).get("podAntiAffinity", {})
    terms = [t["podAffinityTerm"] for t in anti.get("preferredDuringSchedulingIgnoredDuringExecution", [])]
    assert {
        "topologyKey": "kubernetes.io/hostname",
        "labelSelector": spec["selector"],
        "matchLabelKeys": ["pod-template-hash"],
    } in terms


def test_collector_tolerates_the_arm64_pool() -> None:
    """Without this the DaemonSet skips the node, and its logs never reach Loki."""
    values = yaml.safe_load(yaml.safe_load(COLLECTOR.read_text())["spec"]["source"]["helm"]["values"])
    assert TOLERATION in values["tolerations"]
