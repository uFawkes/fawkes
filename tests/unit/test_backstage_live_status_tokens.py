"""0.8 live status: each tool's read-only token reaches Backstage only from OpenBao (#3178, spec criterion 3).

The owner puts each token into OpenBao by hand with scripts/put-secret.sh; no token is in Git or appConfig.
Every variable is optional, so a tool with no token yet cannot stop the portal starting.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TOKENS = {
    "backstage-live-gitlab": {"GITLAB_TOKEN": "token"},
    "backstage-live-jira": {"JIRA_TOKEN": "token"},
    "backstage-live-jenkins": {"JENKINS_USERNAME": "username", "JENKINS_API_TOKEN": "apiKey"},
    "backstage-live-datadog": {"DATADOG_API_KEY": "apiKey", "DATADOG_APP_KEY": "appKey"},
    "backstage-live-pagerduty": {"PAGERDUTY_CLIENT_ID": "clientId", "PAGERDUTY_CLIENT_SECRET": "clientSecret"},
}


def _values() -> dict:
    app = yaml.safe_load((ROOT / "platform/apps/backstage/backstage-application.yaml").read_text())
    return yaml.safe_load(app["spec"]["source"]["helm"]["values"])["backstage"]


def _external_secrets() -> dict:
    docs = yaml.safe_load_all((ROOT / "platform/apps/openbao-secrets/externalsecrets.yaml").read_text())
    return {d["metadata"]["name"]: d for d in docs if d and d.get("kind") == "ExternalSecret"}


@pytest.mark.parametrize("secret", sorted(TOKENS))
def test_each_token_comes_from_its_secret_and_is_optional(secret: str) -> None:
    env = {e["name"]: e for e in _values()["extraEnvVars"]}
    for name, key in TOKENS[secret].items():
        assert "value" not in env[name], name
        assert env[name]["valueFrom"]["secretKeyRef"] == {"name": secret, "key": key, "optional": True}


@pytest.mark.parametrize("secret", sorted(TOKENS))
def test_an_external_secret_reads_it_from_openbao(secret: str) -> None:
    es = _external_secrets()[secret]
    assert es["metadata"]["namespace"] == "fawkes"
    assert es["spec"]["secretStoreRef"] == {"kind": "ClusterSecretStore", "name": "openbao"}
    assert es["spec"]["dataFrom"] == [{"extract": {"key": f"fawkes/{secret}"}}]


def test_no_live_status_token_is_written_in_app_config() -> None:
    text = yaml.safe_dump(_values()["appConfig"])
    for names in TOKENS.values():
        for name in names:
            assert name not in text or "${" + name + "}" in text, name
