"""fawkes.config.yaml names the GitHub organisation that holds this deployment's repos (#3078).

The repos moved from paruff to uFawkes; the portal's catalog reads the golden-path repos from github.com/uFawkes/.
gitHost.org must name that organisation, or anything rendered from it points at the old one. registry.org stays
paruff: the images are still published under ghcr.io/paruff.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((ROOT / "fawkes.config.yaml").read_text())
BACKSTAGE = (ROOT / "platform/apps/backstage/backstage-application.yaml").read_text()


def test_git_host_org_is_the_org_the_catalog_reads_from() -> None:
    orgs = set(re.findall(r"target: https://github\.com/([^/]+)/[\w-]+-fawkes-path/", BACKSTAGE))
    assert orgs == {"uFawkes"}, orgs
    assert CONFIG["gitHost"]["org"] in orgs


def test_the_registry_org_is_unchanged() -> None:
    assert CONFIG["registry"] == {"host": "ghcr.io", "org": "paruff"}
