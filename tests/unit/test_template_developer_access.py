"""A developer must be able to push to the service they scaffold (AC-BETA-01).

publish:github gives the org's developers team nothing by default and protects main with one
required review, so a developer could neither push nor merge alone. The GitOps repo stays
approvers-only: prod builds from base/, which no code owner covers.
"""

from pathlib import Path

import pytest
import yaml

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
NAMES = ["python-service", "nodejs-service", "java-service"]


def _publish_input(name: str, step_id: str) -> dict:
    template = yaml.safe_load((TEMPLATES / name / "template.yaml").read_text())
    return next(s for s in template["spec"]["steps"] if s["id"] == step_id)["input"]


@pytest.mark.parametrize("name", NAMES)
def test_developers_can_push_to_the_app_repo(name: str) -> None:
    publish = _publish_input(name, "publish")
    assert publish.get("collaborators") == [{"team": "developers", "access": "push"}]


@pytest.mark.parametrize("name", NAMES)
def test_developer_can_merge_their_own_app_pr(name: str) -> None:
    assert _publish_input(name, "publish").get("requiredApprovingReviewCount") == 0


@pytest.mark.parametrize("name", NAMES)
def test_developers_cannot_push_to_the_gitops_repo(name: str) -> None:
    publish = _publish_input(name, "publish-gitops")
    assert [c["team"] for c in publish["collaborators"]] == ["approvers"]
