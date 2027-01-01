"""Argo CD deploys the DevEx service, and the portal reads its value stream API (#3177, slice 5e)."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = "platform/apps/devex-service/devex-service-application.yaml"
BOOTSTRAP = ROOT / "platform/bootstrap/path-based-applications.yaml"
BACKSTAGE = ROOT / "platform/apps/backstage/backstage-application.yaml"


def test_argo_cd_deploys_the_devex_service_manifests() -> None:
    app = yaml.safe_load((ROOT / APP).read_text())
    assert app["metadata"]["name"] == "devex-service"
    assert app["spec"]["source"]["path"] == "platform/apps/devex-service"
    assert app["spec"]["destination"]["namespace"] == "fawkes"


def test_the_bootstrap_registers_it() -> None:
    assert f'- path: "{APP}"' in BOOTSTRAP.read_text()


def test_the_portal_reaches_the_value_stream_api_read_only_and_without_a_credential() -> None:
    helm = yaml.safe_load(yaml.safe_load(BACKSTAGE.read_text())["spec"]["source"]["helm"]["values"])
    endpoints = helm["backstage"]["appConfig"]["proxy"]["endpoints"]
    # No headers and no credentials key: Backstage then admits signed-in users only and adds no token.
    assert endpoints == {
        "/vsm": {"target": "http://devex-service.fawkes.svc/vsm", "allowedMethods": ["GET"]},
    }
