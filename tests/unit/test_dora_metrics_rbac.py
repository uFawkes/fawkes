"""dora-metrics may read the production Applications it measures, and nothing else (#3671).

The owner chose Kubernetes RBAC over an Argo CD token (29 Dec 2026).
"""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

APP = Path(__file__).resolve().parents[2] / "platform" / "apps" / "dora-metrics"
SUBJECT = {"kind": "ServiceAccount", "name": "dora-metrics", "namespace": "fawkes"}


@pytest.fixture(scope="module")
def docs() -> list[dict]:
    kubectl = shutil.which("kubectl")
    if kubectl is None:
        pytest.skip("kubectl is not installed")
    built = subprocess.run([kubectl, "kustomize", str(APP)], capture_output=True, text=True, check=True)
    return [d for d in yaml.safe_load_all(built.stdout) if d]


def _one(docs: list[dict], kind: str) -> dict:
    (found,) = [d for d in docs if d["kind"] == kind]
    return found


def test_the_role_reads_only_the_measured_production_applications(docs):
    role = _one(docs, "Role")
    assert role["metadata"]["namespace"] == "argocd"
    assert role["rules"] == [
        {
            "apiGroups": ["argoproj.io"],
            "resources": ["applications"],
            "resourceNames": ["python-fawkes-path-prod", "invoices-fawkes-path-prod"],
            "verbs": ["get"],
        }
    ]


def test_the_binding_gives_that_role_to_dora_metrics_only(docs):
    binding = _one(docs, "RoleBinding")
    assert binding["metadata"]["namespace"] == "argocd"
    assert binding["roleRef"] == {
        "apiGroup": "rbac.authorization.k8s.io",
        "kind": "Role",
        "name": _one(docs, "Role")["metadata"]["name"],
    }
    assert binding["subjects"] == [SUBJECT]


def test_everything_else_stays_in_fawkes(docs):
    others = [d for d in docs if d["kind"] not in ("Role", "RoleBinding")]
    assert sorted(d["kind"] for d in others) == ["Deployment", "Service", "ServiceAccount", "ServiceMonitor"]
    assert {d["metadata"]["namespace"] for d in others} == {"fawkes"}


def test_the_pod_has_the_service_account_token(docs):
    spec = _one(docs, "Deployment")["spec"]["template"]["spec"]
    assert spec["serviceAccountName"] == "dora-metrics"
    assert spec["automountServiceAccountToken"] is True
