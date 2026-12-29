"""A repo Fawkes didn't create gets a catalog entity with links in at least five roadmap categories (#3177, AC-CP-01).

templates/register-existing-repo/catalog-info.yaml is the file a team copies into its repo. Each link's `type` is its
roadmap category (spec decision D3), so the Tools card can group them and this test can count them. 0.7 shows links
only (D1): nothing here needs a token, proxy entry or backend plugin.
"""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ENTITY = ROOT / "templates" / "register-existing-repo" / "catalog-info.yaml"
DOC = ROOT / "docs" / "how-to" / "register-an-existing-repo.md"
# docs/ai-sdlc/release-roadmap/plan.md, "Category" table.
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


def _entity() -> dict:
    return yaml.safe_load(ENTITY.read_text())


def test_the_entity_is_a_component_with_its_source_location() -> None:
    entity = _entity()
    assert entity["apiVersion"] == "backstage.io/v1alpha1"
    assert entity["kind"] == "Component"
    assert entity["metadata"]["annotations"]["backstage.io/source-location"].startswith("url:")


def test_links_cover_at_least_five_roadmap_categories() -> None:
    links = _entity()["metadata"]["links"]
    types = {link["type"] for link in links}
    assert types <= CATEGORIES, types - CATEGORIES
    assert len(types) >= 5, types


def test_every_link_has_a_url_and_a_title() -> None:
    for link in _entity()["metadata"]["links"]:
        assert link["url"].startswith("https://"), link
        assert link["title"], link


def test_nothing_needs_credentials() -> None:
    text = ENTITY.read_text().lower()
    for word in ("token", "secret", "password", "proxy"):
        assert word not in text, word


def test_the_doc_points_at_the_entity_and_names_every_category() -> None:
    doc = DOC.read_text()
    assert "templates/register-existing-repo/catalog-info.yaml" in doc
    for category in CATEGORIES:
        assert f"`{category}`" in doc, category
