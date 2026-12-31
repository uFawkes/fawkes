"""ADR-044 / #2353: a Fawkes tag must fix what the bootstrap ApplicationSets deploy.

Each ApplicationSet that reads Application files from the Fawkes repo must take one
revision parameter, ``fawkesRevision``, from a list generator, use it for the git
generator and for any generated Application sourced from the Fawkes repo. An adopter
then pins a release by patching that one value to vX.Y.Z.
"""

import os
import re
import shutil
import subprocess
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


def _run(*cmd: str) -> str:
    if shutil.which(cmd[0]) is None and not os.environ.get("CI"):
        pytest.skip(f"{cmd[0]} not installed")
    result = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
    assert result.returncode == 0, f"{' '.join(cmd)}: {result.stderr}"
    return result.stdout


def _pinned_bootstrap(tmp_path: Path, tag: str) -> dict[str, dict]:
    """Pin the two ApplicationSets as the adopter runbook says, then build the whole bootstrap."""
    copy = tmp_path / "bootstrap"
    shutil.copytree(BOOTSTRAP, copy)
    for name in APPSETS:
        path = copy / name
        path.write_text(path.read_text().replace("fawkesRevision: HEAD", f"fawkesRevision: {tag}"))
    return {d["metadata"]["name"]: d for d in yaml.safe_load_all(_run("kubectl", "kustomize", str(copy))) if d}


@pytest.mark.parametrize("tag", ["v9.9.9", "HEAD"])
def test_pinning_the_applicationsets_pins_networking_and_golden_paths(tmp_path: Path, tag: str) -> None:
    built = _pinned_bootstrap(tmp_path, tag)
    assert built["fawkes-networking"]["spec"]["source"]["targetRevision"] == tag
    services, _ = built["golden-paths"]["spec"]["generators"][0]["matrix"]["generators"]
    assert [g["git"]["revision"] for g in services["matrix"]["generators"]] == [tag, tag]


def _render_template_patch(tmp_path: Path, app_name: str, tag: str) -> object:
    """Render path-based-applications' templatePatch for one app. Helm runs the same Go templates and sprig."""
    patch = _load("path-based-applications.yaml")["spec"].get("templatePatch", "")
    chart = tmp_path / "chart"
    (chart / "templates").mkdir(parents=True)
    (chart / "Chart.yaml").write_text("apiVersion: v2\nname: patch\nversion: 0.1.0\n")
    (chart / "templates" / "patch.yaml").write_text("{{- with .Values.params }}\n" + patch + "\n{{- end }}\n")
    params = {"params": {"metadata": {"name": app_name}, "fawkesRevision": tag}}
    (chart / "values.yaml").write_text(yaml.safe_dump(params))
    return yaml.safe_load(_run("helm", "template", str(chart)))


def _openbao_github_oauth_revision(tmp_path: Path, app_name: str, tag: str) -> str:
    """Apply one app's rendered templatePatch to the openbao-secrets folder."""
    rendered = _render_template_patch(tmp_path, app_name, tag)
    assert isinstance(rendered, dict), f"templatePatch must render a mapping, got {rendered!r}"
    folder = tmp_path / "openbao-secrets"
    shutil.copytree(BOOTSTRAP.parents[0] / "apps" / "openbao-secrets", folder)
    kustomization = yaml.safe_load((folder / "kustomization.yaml").read_text())
    kustomization["patches"] = rendered.get("spec", {}).get("source", {}).get("kustomize", {}).get("patches", [])
    (folder / "kustomization.yaml").write_text(yaml.safe_dump(kustomization))
    built = yaml.safe_load_all(_run("kubectl", "kustomize", str(folder)))
    (appset,) = [d for d in built if d and d["metadata"]["name"] == "openbao-github-oauth"]
    return appset["spec"]["template"]["spec"]["source"]["targetRevision"]


@pytest.mark.parametrize("tag", ["v9.9.9", "HEAD"])
def test_openbao_github_oauth_follows_the_pin(tmp_path: Path, tag: str) -> None:
    assert _openbao_github_oauth_revision(tmp_path, "openbao-secrets", tag) == tag


def test_only_openbao_secrets_gets_the_revision_patch(tmp_path: Path) -> None:
    """A kustomize patch on any other app would fail its build, or turn a plain folder into a kustomization."""
    patch = _load("path-based-applications.yaml")["spec"].get("templatePatch", "")
    assert '{{- if eq .metadata.name "openbao-secrets" }}' in patch
    assert _openbao_github_oauth_revision(tmp_path, "tekton", "v9.9.9") == "HEAD"


def test_other_apps_get_an_empty_patch_not_an_empty_document(tmp_path: Path) -> None:
    """Argo CD merges the rendered text as JSON. An empty document becomes null, on every other path-based app."""
    assert _render_template_patch(tmp_path, "tekton", "v9.9.9") == {}
