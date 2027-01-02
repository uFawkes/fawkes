"""Every Application in platform/apps is installed by the bootstrap, or the install runbook says why not (#2412)."""

import re
from pathlib import Path

import yaml

from tests.unit.test_applicationset_generator_paths import checked_paths

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "adopter-install-aks.md"
HEADING = "### Applications the bootstrap leaves out"
ROW = re.compile(r"^\| `(platform/apps/[^`]+)` \|(.*)\|$", re.MULTILINE)


def application_files() -> set[str]:
    """Files under platform/apps whose own kind is Application, not ones that only mention it."""
    return {
        str(file.relative_to(REPO_ROOT))
        for file in (REPO_ROOT / "platform" / "apps").rglob("*-application.yaml")
        if any(isinstance(d, dict) and d.get("kind") == "Application" for d in yaml.safe_load_all(file.read_text()))
    }


def left_out_rows() -> dict[str, str]:
    """Path to reason, from the runbook's table."""
    _, found, section = RUNBOOK.read_text().partition(HEADING)
    assert found, f"{RUNBOOK.name} has no section '{HEADING}'"
    return {path: reason.strip() for path, reason in ROW.findall(re.split(r"^#+ ", section, flags=re.MULTILINE)[0])}


def test_each_application_is_bootstrapped_or_listed_with_a_reason() -> None:
    bootstrapped = {path for _, _, path in checked_paths(REPO_ROOT)}
    left_out = application_files() - bootstrapped
    assert left_out, "found no Application outside the bootstrap: is the search still right?"
    rows = left_out_rows()
    assert set(rows) == left_out, f"not listed: {left_out - set(rows)}; listed by mistake: {set(rows) - left_out}"
    assert all(rows.values()), "every row needs a reason"
