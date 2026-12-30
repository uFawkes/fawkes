"""ADR-044 / #2353: a Fawkes tag must fix what the bootstrap ApplicationSets deploy.

Each ApplicationSet that reads Application files from the Fawkes repo must take one
revision parameter, ``fawkesRevision``, from a list generator, use it for the git
generator and for any generated Application sourced from the Fawkes repo. An adopter
then pins a release by patching that one value to vX.Y.Z.
"""

import re
from pathlib import Path

import pytest
import yaml

BOOTSTRAP = Path(__file__).resolve().parents[2] / "platform" / "bootstrap"
APPSETS = ["platform-applicationset.yaml", "path-based-applications.yaml"]
FAWKES_REPO = "https://github.com/paruff/fawkes.git"
FAWKES_SOURCE = re.compile(r"https://github\.com/[^/]+/fawkes")


def _load(name: str) -> dict:
    return yaml.safe_load((BOOTSTRAP / name).read_text())


def _matrix_generators(appset: dict) -> list[dict]:
    gens = appset["spec"]["generators"]
    assert len(gens) == 1 and "matrix" in gens[0], "generator must be one matrix"
    inner = gens[0]["matrix"]["generators"]
    assert len(inner) == 2, "matrix takes exactly two generators"
    return inner


@pytest.mark.parametrize("name", APPSETS)
def test_list_generator_supplies_fawkes_revision(name: str) -> None:
    list_gen, _ = _matrix_generators(_load(name))
    elements = list_gen["list"]["elements"]
    # postgresBackups is path-based only: it picks the postgresql app's folder (#3975).
    switches = {"postgresBackups": "true"} if name == "path-based-applications.yaml" else {}
    assert elements == [{"fawkesRevision": "HEAD", **switches}], "one element, defaulting to HEAD"


@pytest.mark.parametrize("name", APPSETS)
def test_git_generator_reads_files_at_fawkes_revision(name: str) -> None:
    _, git_gen = _matrix_generators(_load(name))
    assert git_gen["git"]["repoURL"] == FAWKES_REPO
    assert git_gen["git"]["revision"] == "{{ .fawkesRevision }}"


@pytest.mark.parametrize("name", APPSETS)
def test_generated_app_uses_fawkes_revision_for_fawkes_sources(name: str) -> None:
    appset = _load(name)
    rev = appset["spec"]["template"]["spec"]["source"]["targetRevision"]
    assert ".fawkesRevision" in rev
    assert ".spec.source.targetRevision" in rev, "other repos keep their own revision"
    assert FAWKES_REPO.removesuffix(".git") in rev


@pytest.mark.parametrize("name", APPSETS)
def test_both_spellings_of_the_fawkes_repo_url_are_pinned(name: str) -> None:
    """smart-alerting uses https://github.com/paruff/fawkes without .git (found by
    argocd appset generate); an exact match leaves it on HEAD under a pin."""
    rev = _load(name)["spec"]["template"]["spec"]["source"]["targetRevision"]
    assert 'trimSuffix ".git" .spec.source.repoURL' in rev
    assert f'"{FAWKES_REPO.removesuffix(".git")}"' in rev


@pytest.mark.parametrize("name", APPSETS)
def test_every_fawkes_sourced_app_file_is_pinned_by_the_template(name: str) -> None:
    """The repository moved to uFawkes and app files may name either owner. A spelling the template
    does not list stays on HEAD under a release pin (v0.4.7, tekton)."""
    appset = _load(name)
    _, git_gen = _matrix_generators(appset)
    rev = appset["spec"]["template"]["spec"]["source"]["targetRevision"]
    unpinned = {}
    for entry in git_gen["git"]["files"]:
        app = yaml.safe_load((BOOTSTRAP.parents[1] / entry["path"]).read_text())
        url = app["spec"]["source"]["repoURL"].removesuffix(".git")
        if FAWKES_SOURCE.fullmatch(url) and f'"{url}"' not in rev:
            unpinned[entry["path"]] = url
    assert not unpinned, f"these would stay on HEAD under a release pin: {unpinned}"


@pytest.mark.parametrize("name", APPSETS)
def test_template_pins_the_repo_under_either_owner(name: str) -> None:
    rev = _load(name)["spec"]["template"]["spec"]["source"]["targetRevision"]
    for owner in ("paruff", "uFawkes"):
        assert f'"https://github.com/{owner}/fawkes"' in rev
