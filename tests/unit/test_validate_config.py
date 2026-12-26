"""fawkes.config.yaml is checked against its JSON Schema (#3077, ADR-045): each rule's bad config fails for its own
reason and the error names the field path. The validator runs check-jsonschema; without it these tests skip."""

import copy
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate-config.py"
DROP = object()

pytestmark = pytest.mark.skipif(shutil.which("check-jsonschema") is None, reason="check-jsonschema not installed")
REFS = {"token": "fawkes/tekton-gitops-github-token", "webhookSecret": "fawkes/github-webhook-secret"}

# This deployment (GitHub and Azure), the worked example in docs/ai-sdlc/deployment-config/design.md.
VALID: dict[str, Any] = {
    "schemaVersion": "v1alpha1",
    "deployment": {"name": "ufawkes-dev", "environment": "dev"},
    "domain": {"base": "platform.ufawkes.dev", "tlsIssuer": "letsencrypt-prod"},
    "cloud": {"provider": "azure", "region": "westeurope", "azure": {"cluster_name": "fawkes-aks"}},
    "gitHost": {"kind": "github", "org": "paruff", "secretRefs": REFS},
    "registry": {"host": "ghcr.io", "org": "paruff"},
    "secretStore": {"kind": "openbao", "address": "http://openbao.openbao.svc:8200", "mount": "secret"},
    "services": {
        "sonarqube": {
            "mode": "saas",
            "endpoint": "https://sonarcloud.io",
            "secretRefs": ["fawkes/sonarqube-scan-token"],
        },
        "grafana": {"mode": "self-hosted"},
    },
}


def _with(changes: dict[str, Any]) -> dict[str, Any]:
    cfg = copy.deepcopy(VALID)
    for dotted, value in changes.items():
        *parents, leaf = dotted.split(".")
        node = cfg
        for key in parents:
            node = node.setdefault(key, {})
        if value is DROP:
            del node[leaf]
        else:
            node[leaf] = value
    return cfg


def _validate(tmp_path: Path, cfg: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "fawkes.config.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    "changes",
    [{}, {"cloud": {"provider": "none"}}, {"services.sonarqube.secretRefs": ["fawkes/db/focalboard"]}],
    ids=["this-deployment", "none-no-region", "deeper-ref"],
)
def test_valid_config_passes(tmp_path: Path, changes: dict[str, Any]) -> None:
    proc = _validate(tmp_path, _with(changes))
    assert proc.returncode == 0, proc.stdout + proc.stderr


BAD = [
    ("schemaVersion", {"schemaVersion": "v1"}, "$.schemaVersion: 'v1alpha1' was expected"),
    ("unknown-top-key", {"extra": 1}, "$: Additional properties are not allowed ('extra' was unexpected)"),
    ("name-missing", {"deployment.name": DROP}, "$.deployment: 'name' is a required property"),
    ("name-not-dns-label", {"deployment.name": "UFawkes_Dev"}, "$.deployment.name: 'UFawkes_Dev' does not match"),
    ("name-too-long", {"deployment.name": "a" * 64}, "$.deployment.name: 'aaaa"),
    ("environment-empty", {"deployment.environment": ""}, "$.deployment.environment: '' should be non-empty"),
    ("domain-missing", {"domain": DROP}, "$: 'domain' is a required property"),
    ("base-not-hostname", {"domain.base": "https://x.dev"}, "$.domain.base: 'https://x.dev' does not match"),
    ("tls-issuer-missing", {"domain.tlsIssuer": DROP}, "$.domain: 'tlsIssuer' is a required property"),
    ("provider-gcp", {"cloud.provider": "gcp"}, "$.cloud.provider: 'gcp' is not one of ['azure', 'aws', 'none']"),
    ("provider-missing", {"cloud.provider": DROP}, "$.cloud: 'provider' is a required property"),
    ("region-missing", {"cloud.region": DROP}, "$.cloud: 'region' is a required property"),
    ("azure-unknown-var", {"cloud.azure.vm_size": "x"}, "$.cloud.azure: Additional properties are not allowed"),
    ("azure-var-type", {"cloud.azure.node_max_pods": "50"}, "$.cloud.azure.node_max_pods: '50' is not of type"),
    ("aws-block-on-azure", {"cloud.aws": {"owner": "x"}}, "$.cloud.aws: {'owner': 'x'} should not be valid"),
    ("git-kind-gitlab", {"gitHost.kind": "gitlab"}, "$.gitHost.kind: 'gitlab' is not one of ['github']"),
    ("git-org-missing", {"gitHost.org": DROP}, "$.gitHost: 'org' is a required property"),
    ("git-org-nested", {"gitHost.org": "paruff/sub"}, "$.gitHost.org: 'paruff/sub' does not match"),
    ("git-refs-missing", {"gitHost.secretRefs": DROP}, "$.gitHost: 'secretRefs' is a required property"),
    ("git-webhook-ref", {"gitHost.secretRefs.webhookSecret": DROP}, "'webhookSecret' is a required property"),
    ("git-ref-with-mount", {"gitHost.secretRefs.token": "secret/data/fawkes/t"}, "$.gitHost.secretRefs.token: "),
    ("git-other-key", {"gitHost.baseUrl": "https://ghe.example.com"}, "$.gitHost: Additional properties are not"),
    ("registry-host-url", {"registry.host": "https://ghcr.io"}, "$.registry.host: 'https://ghcr.io' does not match"),
    ("store-kind", {"secretStore.kind": "vault"}, "$.secretStore.kind: 'vault' is not one of ['openbao']"),
    ("store-address", {"secretStore.address": DROP}, "$.secretStore: 'address' is a required property"),
    ("store-address-url", {"secretStore.address": "openbao:8200"}, "$.secretStore.address: 'openbao:8200' does not"),
    ("store-mount", {"secretStore.mount": DROP}, "$.secretStore: 'mount' is a required property"),
    ("service-no-app-dir", {"services.nosuchapp": {"mode": "self-hosted"}}, "$.services: 'nosuchapp' is not one of"),
    ("mode-missing", {"services.grafana.mode": DROP}, "$.services.grafana: 'mode' is a required property"),
    ("mode-unknown", {"services.grafana.mode": "managed"}, "$.services.grafana.mode: 'managed' is not one of"),
    ("service-unknown-key", {"services.grafana.token": "abc"}, "$.services.grafana: Additional properties are not"),
    ("saas-no-endpoint", {"services.sonarqube.endpoint": DROP}, "$.services.sonarqube: 'endpoint' is a required"),
    ("saas-no-refs", {"services.sonarqube.secretRefs": DROP}, "$.services.sonarqube: 'secretRefs' is a required"),
    ("endpoint-http", {"services.sonarqube.endpoint": "http://x.io"}, "$.services.sonarqube.endpoint: 'http://x.io'"),
    ("off-url", {"services.loki": {"mode": "disabled", "endpoint": "https://l"}}, "$.services.loki.endpoint: 'h"),
    ("off-refs", {"services.loki": {"mode": "disabled", "secretRefs": ["fawkes/l"]}}, "$.services.loki.secretRefs: ["),
    ("ref-data", {"services.sonarqube.secretRefs": ["data/token"]}, "$.services.sonarqube.secretRefs[0]: 'data/"),
    ("ref-mount", {"services.sonarqube.secretRefs": ["secret/fawkes/t"]}, "$.services.sonarqube.secretRefs[0]: "),
    ("argocd-saas", {"services.argocd": {"mode": "saas"}}, "$.services.argocd.mode: 'self-hosted' was expected"),
    ("openbao-disabled", {"services.openbao": {"mode": "disabled"}}, "$.services.openbao.mode: 'self-hosted' was"),
    ("harbor-saas", {"services.harbor": {"mode": "saas"}}, "$.services.harbor.mode: 'saas' is not one of"),
    ("refs-without-openbao", {"secretStore.kind": "vault"}, "$.services.sonarqube.secretRefs: ['fawkes/sonarqube"),
]


@pytest.mark.parametrize(("changes", "expected"), [b[1:] for b in BAD], ids=[b[0] for b in BAD])
def test_each_rule_fails_with_its_field_path(tmp_path: Path, changes: dict[str, Any], expected: str) -> None:
    proc = _validate(tmp_path, _with(changes))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert expected in proc.stdout, proc.stdout + proc.stderr


def test_every_error_is_reported(tmp_path: Path) -> None:
    proc = _validate(tmp_path, _with({"domain.base": DROP, "registry.host": DROP}))
    assert "$.domain: 'base' is a required property" in proc.stdout
    assert "$.registry: 'host' is a required property" in proc.stdout
