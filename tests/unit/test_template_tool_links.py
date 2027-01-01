"""A service made from a golden-path template links its own tools on its portal page (#3177, slice 5f)."""

import re
from pathlib import Path

import pytest
import yaml

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
CATEGORIES = {
    "source-control",
    "container-registry",
    "planning",
    "ci",
    "cd",
    "observability",
    "on-call",
    "code-quality",
}
VALUES = {
    "values.name": "orders",
    "(values.repoUrl | parseRepoUrl).owner": "acme",
    "(values.repoUrl | parseRepoUrl).repo": "orders-service",
}


def _links(language: str) -> list[dict]:
    text = (TEMPLATES / f"{language}-service/skeleton/catalog-info.yaml").read_text()
    rendered = re.sub(r"\$\{\{ (.+?) \}\}", lambda m: VALUES.get(m.group(1), "x"), text)
    return next(yaml.safe_load_all(rendered))["metadata"].get("links", [])


@pytest.mark.parametrize("language", ["python", "java", "nodejs"])
def test_links_cover_five_categories_in_the_services_own_repos(language: str) -> None:
    links = _links(language)
    types = {link["type"] for link in links}
    assert types <= CATEGORIES
    assert len(types) >= 5, types
    for link in links:
        assert link["title"]
        assert re.match(r"https://github\.com/acme/orders-service(-gitops)?(/|$)", link["url"]), link


def test_every_language_has_the_same_links() -> None:
    assert _links("python") == _links("java") == _links("nodejs")
