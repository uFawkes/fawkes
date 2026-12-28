"""A scaffolded Java or Node.js service is built as that language, read from its repo name (#3804, Q1 option 1).

`uFawkes/<name>-java-fawkes-path` and `<name>-nodejs-fawkes-path` go to their own trigger, which passes `language`;
any other `<name>-fawkes-path` keeps the Python trigger and passes none. The admission policy only lets a run carry
the language its app-repo names, and makes a Java or Node.js name carry it.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOCS = [
    d for d in yaml.safe_load_all((ROOT / "platform/apps/tekton/eventlistener-github-skeleton.yaml").read_text()) if d
]


def _doc(kind: str, name: str) -> dict:
    return next(d for d in DOCS if d["kind"] == kind and d["metadata"]["name"] == name)


def _trigger(name: str) -> dict:
    return {t["name"]: t for t in _doc("EventListener", "github-push-listener")["spec"]["triggers"]}[name]


def _cel(trigger: dict) -> dict:
    cel = next(i for i in trigger["interceptors"] if i["ref"]["name"] == "cel")
    return {p["name"]: p["value"] for p in cel["params"]}


def _patterns(cel_filter: str) -> list[re.Pattern]:
    return [re.compile(p) for p in re.findall(r"matches\('([^']+)'\)", cel_filter)]


def _python_trigger_takes(full_name: str) -> bool:
    f = _cel(_trigger("github-push-scaffolded-trigger"))["filter"]
    include, exclude = _patterns(f)
    assert "!body.repository.name.matches(" in " ".join(f.split()), "the language names must be excluded"
    name = full_name.split("/", 1)[1]
    return bool(include.search(full_name)) and not exclude.search(name)


def _language_trigger_takes(full_name: str) -> bool:
    (pattern,) = _patterns(_cel(_trigger("github-push-scaffolded-language-trigger"))["filter"])
    return bool(pattern.search(full_name))


def test_each_name_reaches_exactly_one_scaffolded_trigger():
    for repo in ["uFawkes/orders-fawkes-path", "uFawkes/my-java-tools-fawkes-path"]:
        assert _python_trigger_takes(repo) and not _language_trigger_takes(repo), repo
    for repo in ["uFawkes/orders-java-fawkes-path", "uFawkes/orders-nodejs-fawkes-path"]:
        assert _language_trigger_takes(repo) and not _python_trigger_takes(repo), repo
    for repo in [
        "uFawkes/java-fawkes-path",
        "uFawkes/orders-java-fawkes-path-gitops",
        "paruff/orders-java-fawkes-path",
    ]:
        assert not _language_trigger_takes(repo), repo


def test_language_trigger_keeps_the_hmac_check_and_main_only_and_sets_the_language():
    trigger = _trigger("github-push-scaffolded-language-trigger")
    assert any(i["ref"]["name"] == "github" for i in trigger["interceptors"])
    cel = _cel(trigger)
    assert "body.ref == 'refs/heads/main'" in cel["filter"]
    overlays = {o["key"]: o["expression"] for o in cel["overlays"]}
    assert "'-java-fawkes-path'" in overlays["language"] and "'nodejs'" in overlays["language"]
    assert {"name": "language", "value": "$(extensions.language)"} in trigger["bindings"]
    assert {"ref": "github-push-scaffolded-binding"} in trigger["bindings"]
    assert trigger["template"]["ref"] == "github-push-scaffolded-language-template"


def test_language_template_is_the_scaffolded_run_plus_language():
    plain = _doc("TriggerTemplate", "github-push-scaffolded-template")["spec"]["resourcetemplates"][0]["spec"]
    lang = _doc("TriggerTemplate", "github-push-scaffolded-language-template")["spec"]["resourcetemplates"][0]["spec"]
    extra = [p for p in lang["params"] if p not in plain["params"]]
    assert extra == [{"name": "language", "value": "$(tt.params.language)"}]
    assert {k: v for k, v in lang.items() if k != "params"} == {k: v for k, v in plain.items() if k != "params"}


def test_python_scaffolded_runs_still_pass_no_language():
    run = _doc("TriggerTemplate", "github-push-scaffolded-template")["spec"]["resourcetemplates"][0]["spec"]
    assert "language" not in {p["name"] for p in run["params"]}


def _params_rule() -> str:
    policy = _doc("ValidatingAdmissionPolicy", "github-listener-pipelineruns")
    return " ".join(next(v["expression"] for v in policy["spec"]["validations"] if "param" in v["message"]).split())


def test_policy_allows_a_scaffolded_language_only_when_the_app_repo_names_it():
    rule = _params_rule()
    assert (
        '(p.name == "language" && p.value in ["java", "nodejs"] && object.spec.params.exists(q, '
        'q.name == "app-repo" && (q.value == "uFawkes/" + p.value + "-fawkes-path" || '
        'q.value.endsWith("-" + p.value + "-fawkes-path"))))'
    ) in rule
    assert '"python"' not in rule, "a run may never ask for python by name"
    assert '{"name": "language"' not in rule, "no language value may pass on its own, apart from its app-repo"


def test_policy_makes_a_java_or_nodejs_name_carry_its_language():
    rule = _params_rule()
    assert (
        '(p.name == "app-repo" && (!p.value.matches("-(java|nodejs)-fawkes-path$") || '
        'object.spec.params.exists(l, l.name == "language" && p.value.endsWith("-" + l.value + "-fawkes-path"))))'
    ) in rule
