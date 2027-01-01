"""The DevEx service, with the VSM API and its collector, as it will be deployed (#3177, slice 5e)."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
K8S = ROOT / "platform/apps/devex-service"
ENVIRONMENTS = ("staging", "prod")


def _docs(kind: str) -> dict[str, dict]:
    found = [d for f in sorted(K8S.glob("*.yaml")) for d in yaml.safe_load_all(f.read_text()) if d]
    return {d["metadata"]["name"]: d for d in found if d["kind"] == kind}


def _pods() -> dict[str, dict]:
    return {
        "api": _docs("Deployment")["devex-service"]["spec"]["template"]["spec"],
        "collector": _docs("CronJob")["vsm-collector"]["spec"]["jobTemplate"]["spec"]["template"]["spec"],
    }


@pytest.mark.parametrize("name", ["api", "collector"])
def test_pods_are_hardened_and_bounded(name: str) -> None:
    pod = _pods()[name]
    assert pod["securityContext"]["runAsNonRoot"] is True
    for container in pod["containers"] + pod.get("initContainers", []):
        context = container["securityContext"]
        assert context["readOnlyRootFilesystem"] is True and context["allowPrivilegeEscalation"] is False
        assert context["capabilities"] == {"drop": ["ALL"]}
        assert {"requests", "limits"} <= set(container["resources"])


def test_one_image_everywhere_in_the_file_the_build_updates() -> None:
    images = {c["image"] for pod in _pods().values() for c in pod["containers"] + pod.get("initContainers", [])}
    (image,) = images
    assert not image.endswith(":latest")
    # The build's GitOps step rewrites deployment.yaml only, so every use of the image must be in that file.
    assert (K8S / "deployment.yaml").read_text().count(f"image: {image}") == 3


def test_only_the_collector_can_read_the_cluster_and_only_what_it_needs() -> None:
    pods = _pods()
    assert pods["api"]["automountServiceAccountToken"] is False
    assert pods["collector"]["serviceAccountName"] == "vsm-collector"
    env = {e["name"]: e.get("value") for e in pods["collector"]["containers"][0]["env"]}
    services = [repo.split("/")[1] for repo in env["VSM_SERVICES"].split(",")]
    assert not _docs("ClusterRole")
    rules = {name: role["rules"] for name, role in _docs("Role").items()}
    assert rules == {
        "vsm-collector-read-pipelineruns": [
            {"apiGroups": ["tekton.dev"], "resources": ["pipelineruns"], "verbs": ["list"]}
        ],
        "vsm-collector-read-applications": [
            {
                "apiGroups": ["argoproj.io"],
                "resources": ["applications"],
                "resourceNames": [f"{service}-{environment}" for service in services for environment in ENVIRONMENTS],
                "verbs": ["get"],
            }
        ],
    }


def test_the_tables_are_migrated_before_the_api_starts() -> None:
    (migrate,) = _pods()["api"]["initContainers"]
    assert migrate["command"] == ["alembic", "-c", "app/vsm/alembic.ini", "upgrade", "head"]


def test_runs_never_overlap() -> None:
    assert _docs("CronJob")["vsm-collector"]["spec"]["concurrencyPolicy"] == "Forbid"


def test_every_secret_used_comes_from_openbao() -> None:
    assert not _docs("Secret")
    used = set(re.findall(r"secretKeyRef: \{name: ([\w-]+)", (K8S / "deployment.yaml").read_text()))
    external = (ROOT / "platform/apps/openbao-secrets/externalsecrets.yaml").read_text()
    assert used == {"db-vsm-credentials", "dora-metrics-github-token"}
    assert all(f"metadata: {{name: {name}, namespace: fawkes}}" in external for name in used)
