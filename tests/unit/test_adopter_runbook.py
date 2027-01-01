"""The adopter install runbook can be followed as written (#2353, AC-BETA-03)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
RUNBOOK = ROOT / "docs/runbooks/adopter-install-aks.md"
EXAMPLES = ROOT / "infra/terraform/modules/azure/examples/adopter"
TAG = re.compile(r"v\d+\.\d+\.\d+")


def _install_tag() -> str:
    clone = re.search(r"git clone --depth 1 --branch (v\d+\.\d+\.\d+) ", RUNBOOK.read_text())
    assert clone, "step 0 must clone a release tag"
    return clone.group(1)


def test_the_runbook_and_the_example_roots_name_one_release() -> None:
    """Step 1 copies the roots from the clone; a different ?ref= would mix two releases."""
    assert set(TAG.findall(RUNBOOK.read_text())) == {_install_tag()}
    for name in ("aks", "argocd"):
        refs = set(re.findall(r"\?ref=(v[\d.]+)", (EXAMPLES / name / "main.tf.example").read_text()))
        assert refs == {_install_tag()}, name


def test_step_5_pins_the_whole_bootstrap_to_the_release(tmp_path: Path) -> None:
    """Runs the runbook's own commands, then builds what they leave behind."""
    if shutil.which("kubectl") is None:
        pytest.skip("kubectl not installed")
    step = RUNBOOK.read_text().split("\n## 5. ", 1)[1].split("\n## ", 1)[0]
    edits = [b for b in re.findall(r"```bash\n(.*?)```", step, re.DOTALL) if "fawkesRevision" in b]
    assert len(edits) == 1, "step 5 needs one block of commands that sets the release"
    assert "kubectl" not in edits[0], "the edit must be reviewable before anything is applied"
    (tmp_path / "fawkes-src").symlink_to(ROOT)
    (tmp_path / "my-infra").mkdir()
    done = subprocess.run(["bash", "-euc", edits[0]], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    copy = tmp_path / "my-infra" / "bootstrap"
    built = subprocess.run(["kubectl", "kustomize", str(copy)], capture_output=True, text=True, check=False)
    assert built.returncode == 0, built.stderr
    assert "HEAD" not in built.stdout
    docs = {d["metadata"]["name"]: d for d in yaml.safe_load_all(built.stdout) if d}
    (element,) = docs["path-based-applications"]["spec"]["generators"][0]["matrix"]["generators"][0]["list"]["elements"]
    assert element == {"fawkesRevision": _install_tag(), "postgresBackups": "false"}
    assert sorted(p.name for p in copy.iterdir()) == sorted(p.name for p in (ROOT / "platform/bootstrap").iterdir())


def test_step_3_asks_for_credentials_the_example_cluster_accepts() -> None:
    """The example turns on Azure RBAC and gives nobody a role, so a plain sign-in is refused, even the owner's."""
    example = (EXAMPLES / "aks" / "main.tf.example").read_text()
    step = RUNBOOK.read_text().split("\n## 3. ", 1)[1].split("\n## ", 1)[0]
    if "azurerm_role_assignment" not in example:
        assert "az aks get-credentials --admin" in step


@pytest.mark.parametrize("tool", ["jq", "openssl", "htpasswd"])
def test_the_tools_the_secret_scripts_call_are_listed_up_front(tool: str) -> None:
    scripts = [(ROOT / "scripts" / f"{n}-secrets.sh").read_text() for n in ("bootstrap", "store")]
    assert any(re.search(rf"\b{tool}\b", s) for s in scripts), "no longer used: drop it from the runbook and here"
    before = RUNBOOK.read_text().split("\n## Before you start", 1)[1].split("\n## ", 1)[0]
    assert f"`{tool}`" in before
