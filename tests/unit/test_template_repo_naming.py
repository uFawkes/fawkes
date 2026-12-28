"""Each service form accepts a repository only if the pipeline would build it (#2354).

The Tekton listener starts a run only for a repo whose full name matches the pattern in
`github-push-scaffolded-trigger`. The forms accepted any owner and name, so a service could get a
repo that never builds. RepoUrlPicker's value is one string, `github.com?owner=<owner>&repo=<name>`
(owner before repo), and Backstage checks it against the parameter's JSON Schema `pattern`, in the
browser and again when a task is created through the API.
"""

import re
from pathlib import Path
from urllib.parse import urlencode

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
FORMS = ["python-service", "java-service", "nodejs-service"]
# A Java or Node.js service's name ends in -java-fawkes-path or -nodejs-fawkes-path, so the
# language trigger builds it as that language (#3804).
SUFFIX = {"python-service": "", "java-service": "-java", "nodejs-service": "-nodejs"}


def _trigger_pattern(form: str = "python-service") -> str:
    docs = yaml.safe_load_all((ROOT / "platform/apps/tekton/eventlistener-github-skeleton.yaml").read_text())
    listener = next(d for d in docs if d and d["kind"] == "EventListener")
    name = "github-push-scaffolded-language-trigger" if SUFFIX[form] else "github-push-scaffolded-trigger"
    trigger = next(t for t in listener["spec"]["triggers"] if t["name"] == name)
    params = [p for i in trigger["interceptors"] for p in i.get("params", [])]
    cel_filter = next(p["value"] for p in params if p["name"] == "filter")
    match = re.search(r"full_name\.matches\('([^']+)'\)", cel_filter)
    assert match, "the trigger no longer selects repositories by a name pattern"
    return match.group(1).replace("-(java|nodejs)-fawkes-path", f"{SUFFIX[form]}-fawkes-path")


def _name(form: str, repo: str) -> str:
    return repo.replace("-fawkes-path", f"{SUFFIX[form]}-fawkes-path", 1)


def _repo_url(form: str) -> dict:
    path = ROOT / "templates" / form / "template.yaml"
    for page in yaml.safe_load(path.read_text())["spec"]["parameters"]:
        if "$yaml" in page:  # Backstage inlines these when it reads the template
            page = yaml.safe_load((path.parent / page["$yaml"]).read_text())
        if "repoUrl" in page["properties"]:
            return page["properties"]["repoUrl"]
    raise AssertionError(f"{form} has no repoUrl parameter")


def _accepts(form: str, owner: str, repo: str, host: str = "github.com") -> bool:
    value = f"{host}?{urlencode({'owner': owner, 'repo': repo})}"
    return re.search(_repo_url(form).get("pattern", ""), value) is not None


@pytest.mark.parametrize("form", FORMS)
def test_form_rule_is_the_triggers_pattern(form: str) -> None:
    owner, name = _trigger_pattern(form).removeprefix("^").split("/", 1)
    field = _repo_url(form)
    assert field.get("pattern") == rf"^github\.com\?owner={owner}&repo={name}"
    assert field.get("ui:options", {}).get("allowedOwners") == [owner]


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("repo", ["orders-fawkes-path", "order-api-2-fawkes-path"])
def test_form_accepts_a_name_the_pipeline_builds(form: str, repo: str) -> None:
    repo = _name(form, repo)
    assert re.search(_trigger_pattern(form), f"uFawkes/{repo}")
    assert _accepts(form, "uFawkes", repo)


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("paruff", "orders-fawkes-path"),
        ("ufawkes", "orders-fawkes-path"),
        ("uFawkes", "orders"),
        ("uFawkes", "fawkes-path"),
        ("uFawkes", "Orders-fawkes-path"),
        ("uFawkes", "my_orders-fawkes-path"),
        ("uFawkes", "my--orders-fawkes-path"),
        ("uFawkes", "orders-fawkes-path-gitops"),
    ],
)
def test_form_refuses_a_repository_the_pipeline_ignores(form: str, owner: str, repo: str) -> None:
    repo = _name(form, repo)
    assert not re.search(_trigger_pattern(form), f"{owner}/{repo}")
    assert not _accepts(form, owner, repo)


@pytest.mark.parametrize("repo", ["orders-fawkes-path", "orders-java-fawkes-path"])
def test_nodejs_form_refuses_a_name_built_as_another_language(repo: str) -> None:
    assert not _accepts("nodejs-service", "uFawkes", repo)


@pytest.mark.parametrize("form", FORMS)
def test_form_refuses_another_host(form: str) -> None:
    assert not _accepts(form, "uFawkes", _name(form, "orders-fawkes-path"), host="gitlab.com")


@pytest.mark.parametrize("form", FORMS)
def test_help_text_says_the_rule(form: str) -> None:
    text = _repo_url(form).get("description", "")
    for part in ("uFawkes", f"{SUFFIX[form]}-fawkes-path", "lower-case letters", "digits", "single dashes"):
        assert part in text, f"the help text does not mention {part!r}"
