"""Skill snippets keep secrets off the command line and pin actions as the repo does (#3939)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / ".agents" / "skills"
SECRET_WRITE = re.compile(r"bao kv (?:put|patch)|vault kv (?:put|patch)|put-secret\.sh")
KEY_VALUE = re.compile(r"^[A-Za-z0-9_][\w.-]*=(.*)$")
USES = re.compile(r"uses:\s*([\w.-]+/[\w./-]+)@(\S+)")


def workflow_pins() -> dict[str, set[str]]:
    """action -> the commit SHAs .github/workflows pins it to."""
    pins: dict[str, set[str]] = {}
    for path in (ROOT / ".github" / "workflows").glob("*.y*ml"):
        for action, ref in USES.findall(path.read_text()):
            pins.setdefault(action, set()).add(ref)
    return pins


def test_openbao_secret_sync_reads_values_from_stdin_or_a_file():
    skill = (SKILLS / "openbao-secret-sync" / "SKILL.md").read_text()
    lines = [line for line in skill.splitlines() if SECRET_WRITE.search(line)]
    assert lines, "the skill no longer shows how to store a value"
    inline = []
    for line in lines:
        for word in line.split():
            value = KEY_VALUE.match(word.strip("`"))
            if value and value.group(1) != "-" and not value.group(1).startswith("@"):
                inline.append(word)
    assert not inline, f"secret values on the command line: {inline}"


@pytest.mark.parametrize("name", ["lang-go", "lang-python"])
def test_ci_snippet_pins_actions_to_the_repos_shas(name):
    skill = (SKILLS / name / "SKILL.md").read_text()
    uses = USES.findall(skill)
    assert uses
    pins = workflow_pins()
    for action, ref in uses:
        assert re.fullmatch(r"[0-9a-f]{40}", ref), f"{action}@{ref} is not a commit SHA"
        assert ref in pins.get(action, set()), f"{action}@{ref} is not the SHA .github/workflows pins"
    assert not re.search(r"version:\s*latest", skill)
