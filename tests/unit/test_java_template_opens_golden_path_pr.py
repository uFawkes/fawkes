"""Scaffolding a Java service also creates its GitOps repo and opens its golden-paths PR (#3804, task 2).

The same steps as the Python template (#2599): publish <repo>-gitops from gitops-skeleton/, open a PR
adding platform/apps/golden-paths/<repo>/config.yaml, and add the push webhook that starts the pipeline.
The port is fixed at 8080 in the skeleton, so no port value is passed (the owner's answer to Q2).
A person still reviews and merges the PR: nothing here may merge it automatically.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "templates" / "java-service" / "template.yaml"
CONFIG = ROOT / "templates" / "java-service" / "golden-path-config" / "config.yaml"
CODEOWNERS = ROOT / "templates" / "java-service" / "gitops-skeleton" / ".github" / "CODEOWNERS"
REFERENCE = ROOT / "platform" / "apps" / "golden-paths" / "python-fawkes-path" / "config.yaml"
REPO = "${{ (parameters.repoUrl | parseRepoUrl).repo }}"
OWNER = "${{ (parameters.repoUrl | parseRepoUrl).owner }}"
PLACEHOLDER = re.compile(r"\$\{\{\s*values\.(\w+)\s*\}\}")


def _template() -> dict:
    return yaml.safe_load(TEMPLATE.read_text())


def _steps() -> list[dict]:
    return _template()["spec"]["steps"]


def _step(step_id: str) -> dict:
    return next(s for s in _steps() if s["id"] == step_id)


def test_app_repo_is_public_for_the_anonymous_pipeline_clone():
    assert _step("publish")["input"]["repoVisibility"] == "public"


def test_gitops_repo_is_published_after_the_app_repo():
    ids = [s["id"] for s in _steps()]
    assert ids.index("publish") < ids.index("fetch-gitops") < ids.index("publish-gitops")
    fetch = _step("fetch-gitops")
    assert fetch["action"] == "fetch:template"
    assert fetch["input"]["url"] == "./gitops-skeleton"
    assert fetch["input"]["targetPath"] == "./gitops"
    assert fetch["input"]["values"] == {"name": REPO, "owner": OWNER}


def test_gitops_repo_needs_an_approver_for_prod():
    publish = _step("publish-gitops")["input"]
    assert publish["repoUrl"] == f"github.com?owner={OWNER}&repo={REPO}-gitops"
    assert publish["repoVisibility"] == "public"
    assert publish["sourcePath"] == "./gitops"
    assert publish["requireCodeOwnerReviews"] is True
    assert publish["requiredApprovingReviewCount"] == 0
    assert publish["collaborators"] == [{"team": "approvers", "access": "push"}]
    rules = [line for line in CODEOWNERS.read_text().splitlines() if line and not line.startswith("#")]
    assert rules == ["/overlays/prod/ @${{ values.owner }}/approvers"]


def test_config_pr_comes_after_the_gitops_repo_exists():
    ids = [s["id"] for s in _steps()]
    assert ids.index("publish-gitops") < ids.index("fetch-golden-path") < ids.index("golden-path-pr")
    fetch = _step("fetch-golden-path")
    assert fetch["action"] == "fetch:template"
    assert fetch["input"]["url"] == "./golden-path-config"
    assert fetch["input"]["targetPath"] == "./golden-path"
    assert fetch["input"]["values"] == {"name": REPO, "owner": OWNER}


def test_config_pr_adds_one_golden_path_directory_and_is_left_for_a_person():
    pr = _step("golden-path-pr")
    assert pr["action"] == "publish:github:pull-request"
    assert pr["input"]["repoUrl"] == "github.com?owner=uFawkes&repo=fawkes"
    assert pr["input"]["sourcePath"] == "./golden-path"
    assert pr["input"]["targetPath"] == f"platform/apps/golden-paths/{REPO}"
    assert pr["input"]["branchName"] == f"golden-path/{REPO}"
    assert not [key for key in pr["input"] if "merge" in key.lower()]
    assert pr["input"].get("draft") is not True


def test_push_webhook_starts_the_pipeline():
    hook = _step("webhook")
    assert hook["action"] == "github:webhook"
    assert hook["input"]["repoUrl"] == "${{ parameters.repoUrl }}"
    assert hook["input"]["events"] == ["push"]


def test_form_asks_for_no_port():
    pages = _template()["spec"]["parameters"]
    assert not [page for page in pages if "port" in page.get("properties", {})]
    assert not [s["id"] for s in _steps() if "port" in s.get("input", {}).get("values", {})]


def test_rendered_config_has_the_shape_the_applicationset_reads():
    values = {"name": "demo-java-fawkes-path", "owner": "uFawkes"}
    rendered = yaml.safe_load(PLACEHOLDER.sub(lambda m: values[m.group(1)], CONFIG.read_text()))
    assert rendered == {
        "name": "demo-java-fawkes-path",
        "repoURL": "https://github.com/uFawkes/demo-java-fawkes-path-gitops.git",
        "targetRevision": "main",
    }
    assert set(rendered) == set(yaml.safe_load(REFERENCE.read_text()))


# The Java naming rule is checked here and, with its -java suffix, in test_template_repo_naming.py.
def _repo_url() -> dict:
    pages = _template()["spec"]["parameters"]
    return next(p["properties"]["repoUrl"] for p in pages if "repoUrl" in p.get("properties", {}))


def _accepts(owner: str, repo: str, host: str = "github.com") -> bool:
    field = _repo_url()
    value = f"{host}?owner={owner}&repo={repo}"
    return bool(re.search(field["pattern"], value)) and len(value) <= field.get("maxLength", len(value))


def _language_trigger_pattern() -> str:
    path = ROOT / "platform" / "apps" / "tekton" / "eventlistener-github-skeleton.yaml"
    listener = next(d for d in yaml.safe_load_all(path.read_text()) if d and d["kind"] == "EventListener")
    trigger = next(t for t in listener["spec"]["triggers"] if t["name"] == "github-push-scaffolded-language-trigger")
    params = [p for i in trigger["interceptors"] for p in i.get("params", [])]
    cel_filter = next(p["value"] for p in params if p["name"] == "filter")
    match = re.search(r"full_name\.matches\('([^']+)'\)", cel_filter)
    assert match, "the language trigger no longer selects repositories by a name pattern"
    return match.group(1)


def test_form_rule_is_the_java_half_of_the_language_trigger():
    owner, name = _language_trigger_pattern().removeprefix("^").split("/", 1)
    field = _repo_url()
    assert field["pattern"] == rf"^github\.com\?owner={owner}&repo={name.replace('(java|nodejs)', 'java')}"
    assert field["ui:options"]["allowedOwners"] == [owner]


def test_form_accepts_java_names_the_pipeline_builds_as_java():
    for repo in ("orders-java-fawkes-path", "order-api-2-java-fawkes-path"):
        assert re.search(_language_trigger_pattern(), f"uFawkes/{repo}")
        assert _accepts("uFawkes", repo)


def test_form_refuses_names_built_as_another_language_or_ignored():
    for owner, repo in [
        ("uFawkes", "orders-fawkes-path"),
        ("uFawkes", "orders-nodejs-fawkes-path"),
        ("uFawkes", "Orders-java-fawkes-path"),
        ("uFawkes", "orders--java-fawkes-path"),
        ("someone", "orders-java-fawkes-path"),
    ]:
        assert not _accepts(owner, repo)
    assert not _accepts("uFawkes", "orders-java-fawkes-path", host="gitlab.com")


def test_help_text_says_the_java_rule():
    text = _repo_url()["description"]
    for part in ("uFawkes", "-java-fawkes-path", "lower-case letters", "digits", "single dashes"):
        assert part in text


def test_form_limits_the_repo_name_to_52_characters():
    # The <repo>-smoke-test label is the longest 63-character-limited name in the skeleton.
    prefix = "orders" + "x" * 40
    longest = (prefix + "-java-fawkes-path")[-52:]
    longest = "a" + longest[1:]
    assert len(longest) == 52
    assert _accepts("uFawkes", longest)
    assert not _accepts("uFawkes", "b" + longest)
