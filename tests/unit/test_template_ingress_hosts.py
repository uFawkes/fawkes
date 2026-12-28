"""No service template ships an Ingress for a domain nobody owns (#3738).

A scaffolded service gets its real host from the deployment's configuration (ADR-045), so a template's own
Ingress uses `.invalid`, which is reserved and never resolves.
Plan: docs/ai-sdlc/golden-path-hostnames/plan.md.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _ingresses() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for path in sorted((ROOT / "templates").glob("*-service/**/*.yaml")):
        text = path.read_text()
        if "kind: Ingress" not in text:
            continue
        for doc in yaml.safe_load_all(text):
            if isinstance(doc, dict) and doc.get("kind") == "Ingress":
                found[str(path.relative_to(ROOT))] = doc
    return found


INGRESSES = _ingresses()


def test_the_scan_finds_each_service_templates_ingress() -> None:
    """Guards the scan: if it finds nothing, the check below proves nothing."""
    assert {
        f"templates/{name}/skeleton/k8s/ingress.yaml" for name in ("python-service", "java-service", "nodejs-service")
    } <= set(INGRESSES)


@pytest.mark.parametrize("where", INGRESSES)
def test_a_template_ingress_uses_only_reserved_hosts(where: str) -> None:
    spec = INGRESSES[where]["spec"]
    hosts = [rule["host"] for rule in spec["rules"]] + [h for entry in spec.get("tls", []) for h in entry["hosts"]]
    assert hosts
    wrong = [host for host in hosts if not host.endswith(".invalid")]
    assert not wrong, f"{where}: {wrong} must end in .invalid; the deployment's configuration sets the real host"


# #3805: the skeletons' docs linked to fawkes.idp, a domain nobody owns, and named one Argo CD app.
# A scaffolded service gets its hosts from the deployment's configuration (ADR-045), and since #3115 its apps are
# <repo>-staging and <repo>-prod. Python was fixed in #3839; Java and Node.js follow.
DOC_SKELETONS = ["python-service", "java-service", "nodejs-service"]
SKELETON_DOCS = [
    f"templates/{skeleton}/skeleton/{name}"
    for skeleton in DOC_SKELETONS
    for name in ("README.md", "docs/api.md", "docs/development.md", "docs/index.md")
]
REPO = "${{ (values.repoUrl | parseRepoUrl).repo }}"


@pytest.mark.parametrize("where", SKELETON_DOCS)
def test_skeleton_docs_link_to_no_made_up_domain(where: str) -> None:
    assert "fawkes.idp" not in (ROOT / where).read_text(), f"{where}: name the tool, or use a value the template has"


@pytest.mark.parametrize("skeleton", DOC_SKELETONS)
def test_skeleton_readme_names_the_real_argo_cd_apps(skeleton: str) -> None:
    readme = (ROOT / f"templates/{skeleton}/skeleton/README.md").read_text()
    assert f"{REPO}-staging" in readme
    assert f"{REPO}-prod" in readme
    assert "argocd app get ${{ values.name }}\n" not in readme
    assert "argocd app sync ${{ values.name }}\n" not in readme


# #3805: no file under templates/ names fawkes.idp, including the Score files and the golden-path-service README.
TEMPLATE_FILES = sorted(
    str(path.relative_to(ROOT))
    for path in (ROOT / "templates").rglob("*")
    if path.is_file() and path.suffix in {".yaml", ".md"}
)


def test_the_template_scan_finds_the_score_files() -> None:
    """Guards the scan below: it must reach the three score.yaml files and the README."""
    assert {
        "templates/golden-path-service/score.yaml",
        "templates/golden-path-service/README.md",
        "templates/python-service/skeleton/score.yaml",
        "templates/java-service/skeleton/score.yaml",
    } <= set(TEMPLATE_FILES)


@pytest.mark.parametrize("where", TEMPLATE_FILES)
def test_no_template_file_names_fawkes_idp(where: str) -> None:
    assert "fawkes.idp" not in (ROOT / where).read_text(), (
        f"{where}: use .invalid; the deployment's configuration sets the real host"
    )
