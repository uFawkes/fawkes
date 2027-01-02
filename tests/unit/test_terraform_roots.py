"""infra/roots.json says where each Terraform root keeps its state, who plans it and who applies it (#4036).

These tests compare the table with the repository and with what the workflow steps do: each step's own
shell runs against a throwaway repo, with `terraform` stubbed.
"""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "infra" / "roots.json"
PLAN = ROOT / ".github/workflows/terraform-plan.yml"
APPLY = ROOT / ".github/workflows/terraform-apply.yml"
GUARD = ROOT / "scripts/check-terraform-plan.sh"
FIELDS = {"path", "backend", "state_key", "plan", "apply", "watches", "reason"}
PLANS = {"pull-request", "hosted", "self-hosted", "never"}
APPLIES = {"ci-hosted", "ci-self-hosted", "ignite", "hand"}
BASH_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"


def _rows() -> dict[str, dict]:
    return {row["path"]: row for row in json.loads(TABLE.read_text())["roots"]} if TABLE.exists() else {}


def _by_path(*names: str) -> list:
    return [pytest.param(n, id=n) for n in names]


def _repo_roots() -> set[str]:
    skip = {".terraform", "modules", "spikes"}
    return {str(f.parent.relative_to(ROOT)) for f in (ROOT / "infra").rglob("*.tf") if not skip & set(f.parts)}


def _declared_backend(root: str) -> str | None:
    text = "\n".join(f.read_text() for f in (ROOT / root).glob("*.tf"))
    found = re.search(r'^\s*backend "(\w+)"', text, re.MULTILINE)
    return found.group(1) if found else None


def _step(workflow: Path, job: str, name: str) -> str:
    steps = yaml.safe_load(workflow.read_text())["jobs"][job]["steps"]
    return next(s["run"] for s in steps if s.get("name") == name)


def _bash(script: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    base = {"PATH": f"{cwd.parent}/bin:{BASH_PATH}", "GITHUB_STEP_SUMMARY": f"{cwd.parent}/summary"}
    done = subprocess.run(
        ["bash", "-c", script], cwd=cwd, env={**base, **env}, capture_output=True, text=True, check=False
    )
    return done


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A throwaway repo with every root, its backend declaration, and a terraform that logs what it is given."""
    repo = tmp_path / "repo"
    for root in _repo_roots():
        (repo / root).mkdir(parents=True, exist_ok=True)
        backend = _declared_backend(root)
        (repo / root / "main.tf").write_text(
            f'terraform {{\n  backend "{backend}" {{}}\n}}\n' if backend else "# none\n"
        )
    (repo / "infra" / "roots.json").write_text(TABLE.read_text())
    (repo / "scripts").mkdir()
    if GUARD.exists():
        (repo / "scripts" / GUARD.name).write_text(GUARD.read_text())
        (repo / "scripts" / GUARD.name).chmod(0o755)
    stub = tmp_path / "bin" / "terraform"
    stub.parent.mkdir()
    stub.write_text(
        "#!/bin/bash\n"
        'NO_CHANGES=\'{"format_version": "1.2"}\'\n'
        f'if [[ "$1" == init && -f backend.hcl ]]; then grep "^key" backend.hcl >> "{tmp_path}/keys"; fi\n'
        'if [[ "$1" == plan && -n "${CHANGES:-}" ]]; then exit 2; fi\n'
        'if [[ "$1" == show && "$*" == *-json* ]]; then cat "${PLAN_JSON:-/dev/stdin}" <<< "$NO_CHANGES"; fi\n'
        'if [[ "$1" == apply ]]; then\n'
        '  [[ -f "${!#}" ]] || { echo "no plan file at ${!#}" >&2; exit 1; }\n'
        f'  echo "${{PWD#{repo.resolve()}/}}" >> "{tmp_path}/applied"\n'
        "fi\n"
    )
    stub.chmod(0o755)
    return repo


def _git(repo: Path, *args: str) -> str:
    # A git hook exports GIT_DIR; inherited, it would point these commands at the real repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args]
    return subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True, check=True).stdout.strip()


def _planned(repo: Path, root: str, event: str) -> str:
    """Where CI plans `root` when a file in it changes, with both clouds configured."""
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD")
    with (repo / root / "main.tf").open("a") as f:
        f.write("# changed\n")
    _git(repo, "commit", "-qam", "change")
    out = repo.parent / "out"
    env = {"EVENT_NAME": event, "ACTOR": "someone", "PR_BASE_SHA": base, "PUSH_BEFORE_SHA": base}
    env |= {"HEAD_SHA": _git(repo, "rev-parse", "HEAD"), "HAS_AWS": "true", "HAS_AZURE": "true"}
    env |= {"GITHUB_OUTPUT": str(out)}
    done = _bash(_step(PLAN, "terraform-plan", "Select changed root modules"), repo, env)
    assert done.returncode == 0, done.stdout + done.stderr
    result = dict(line.split("=", 1) for line in out.read_text().splitlines())
    if root in result["roots"].split(","):
        return "hosted"
    return "self-hosted" if root == "infra/azure-argocd" and result["aks_root"] == "true" else "never"


def test_every_root_has_exactly_one_row() -> None:
    paths = [row["path"] for row in json.loads(TABLE.read_text())["roots"]]
    assert sorted(paths) == sorted(_repo_roots())


def test_every_row_is_complete() -> None:
    assert _rows()
    for path, row in _rows().items():
        assert set(row) == FIELDS, path
        assert row["plan"] in PLANS and row["apply"] in APPLIES, path
        assert row["reason"].strip(), f"{path}: say why it is planned and applied this way"


def test_the_backend_is_the_one_the_root_declares() -> None:
    assert _rows()
    for path, row in _rows().items():
        assert row["backend"] == _declared_backend(path), path
        assert (row["state_key"] is None) == (row["backend"] is None), path


def test_a_root_ci_applies_has_a_remote_backend() -> None:
    applied = [row for row in _rows().values() if row["apply"].startswith("ci-")]
    assert applied
    assert [row["path"] for row in applied if not row["backend"]] == []


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("infra/azure", "backend.tf"),
        ("infra/azure-argocd", "backend.tf"),
        ("infra/aws", "backend.hcl.example"),
    ],
)
def test_the_state_key_is_the_one_a_local_init_uses(path: str, source: str) -> None:
    found = re.search(r'^\s*key\s*=\s*"([^"]+)"', (ROOT / path / source).read_text(), re.MULTILINE)
    assert found
    assert _rows()[path]["state_key"] == found.group(1)


@pytest.mark.parametrize("path", _by_path(*sorted(_repo_roots())))
def test_ci_plans_a_changed_root_where_the_table_says(repo: Path, path: str) -> None:
    expected = {"pull-request": ("hosted", "never"), "hosted": ("hosted", "hosted")}
    plan = _rows()[path]["plan"]
    # The self-hosted jobs run on main only, so on a pull request the same selection starts no job.
    on_push = _planned(repo, path, "push")
    assert on_push == expected.get(plan, (plan, plan))[1]


@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_infra_azure_is_planned_on_a_pull_request_and_on_main(repo: Path, event: str) -> None:
    assert _rows()["infra/azure"]["plan"] == "hosted"
    assert _planned(repo, "infra/azure", event) == "hosted"


@pytest.mark.parametrize("path", ["infra/azure", "infra/azure-argocd", "infra/aws"])
def test_ci_uses_the_state_key_in_the_table(repo: Path, path: str) -> None:
    env = {"TF_STATE_KEY_PREFIX": "azure", "TF_STATE_BUCKET": "b", "TF_STATE_STORAGE_ACCOUNT": "s"}
    env |= {
        "TF_STATE_RESOURCE_GROUP": "g",
        "TF_STATE_CONTAINER": "c",
        "TF_STATE_REGION": "r",
        "TF_STATE_LOCK_TABLE": "t",
    }
    env |= {"GITHUB_WORKSPACE": str(repo), "GITHUB_OUTPUT": str(repo.parent / "out"), "RUNNER_TEMP": str(repo.parent)}
    if _rows()[path]["plan"] == "self-hosted":
        script = _step(APPLY, "aks-plan", "Plan infra/azure-argocd")
    else:
        script = _step(PLAN, "terraform-plan", "Generate Terraform plans")
        script = script.replace("${{ steps.select-roots.outputs.roots }}", path)
    done = _bash(script, repo, env)
    assert done.returncode == 0, done.stdout + done.stderr
    key = (repo.parent / "keys").read_text().split('"')[1]
    assert key == _rows()[path]["state_key"]


def _apply(repo: Path, path: str) -> subprocess.CompletedProcess[str]:
    (repo / "tfplans").mkdir()
    (repo / "tfplans" / f"{path.replace('/', '-')}.tfplan").write_text("plan")
    env = {
        "TF_STATE_BUCKET": "b",
        "TF_STATE_LOCK_TABLE": "t",
        "TF_STATE_RESOURCE_GROUP": "g",
        "TF_STATE_STORAGE_ACCOUNT": "s",
    }
    env |= {"TF_STATE_KEY_PREFIX": "", "TF_STATE_REGION": "", "TF_STATE_CONTAINER": ""}
    return _bash(_step(APPLY, "terraform-apply", "Apply Terraform plans"), repo, env)


def test_ci_does_not_apply_a_root_applied_by_hand(repo: Path) -> None:
    assert _rows()["infra/aws/bootstrap"]["apply"] == "hand"
    assert _apply(repo, "infra/aws/bootstrap").returncode == 0
    assert not (repo.parent / "applied").exists()


@pytest.mark.parametrize("path", ["infra/azure", "infra/aws"])
def test_ci_applies_the_hosted_roots(repo: Path, path: str) -> None:
    assert _rows()[path]["apply"] == "ci-hosted"
    done = _apply(repo, path)
    assert done.returncode == 0, done.stderr
    assert (repo.parent / "applied").read_text().split() == [path]
    assert (repo.parent / "keys").read_text().split('"')[1] == _rows()[path]["state_key"]


def _generate(repo: Path, actions: list[str]) -> subprocess.CompletedProcess[str]:
    change = {"actions": actions, "before": {}, "after": {}}
    plan = {"address": "module.x.azurerm_key_vault.y", "type": "azurerm_key_vault", "change": change}
    (repo.parent / "plan.json").write_text(json.dumps({"format_version": "1.2", "resource_changes": [plan]}))
    env = {"TF_STATE_BUCKET": "", "TF_STATE_STORAGE_ACCOUNT": "s", "TF_STATE_RESOURCE_GROUP": "g"}
    env |= {"TF_STATE_CONTAINER": "c", "TF_STATE_REGION": "", "TF_STATE_LOCK_TABLE": "", "CHANGES": "true"}
    env |= {"PLAN_JSON": str(repo.parent / "plan.json"), "GITHUB_OUTPUT": str(repo.parent / "out")}
    env |= {"GITHUB_WORKSPACE": str(repo)}
    script = _step(PLAN, "terraform-plan", "Generate Terraform plans")
    return _bash(script.replace("${{ steps.select-roots.outputs.roots }}", "infra/azure"), repo, env)


def test_a_plan_with_changes_reaches_the_apply_job(repo: Path) -> None:
    done = _generate(repo, ["update"])
    assert done.returncode == 0, done.stdout + done.stderr
    assert "changes=true" in (repo.parent / "out").read_text()


def test_a_plan_that_deletes_a_vault_never_reaches_the_apply_job(repo: Path) -> None:
    assert _generate(repo, ["delete"]).returncode == 1
    assert not (repo.parent / "out").exists()


def test_a_plan_file_for_an_unknown_root_fails_the_apply(repo: Path) -> None:
    done = _apply(repo, "infra/unknown")
    assert done.returncode == 1
    assert "infra-unknown" in done.stdout


def test_a_root_is_planned_when_a_path_it_watches_changes(repo: Path) -> None:
    """infra/azure-argocd installs Argo CD through infra/terraform/argocd (#2721)."""
    assert _rows()["infra/azure-argocd"]["watches"] == ["infra/terraform/argocd"]
    _planned(repo, "infra/terraform/argocd", "push")
    assert "aks_root=true" in (repo.parent / "out").read_text()


@pytest.mark.parametrize(
    ("workflow", "job", "step"),
    [
        (PLAN, "terraform-plan", "Select changed root modules"),
        (PLAN, "terraform-plan", "Generate Terraform plans"),
        (APPLY, "terraform-apply", "Apply Terraform plans"),
    ],
)
def test_the_hosted_steps_name_no_root_and_no_state_key(workflow: Path, job: str, step: str) -> None:
    lines = _step(workflow, job, step).splitlines()
    script = "\n".join(line for line in lines if not line.strip().startswith("#"))
    assert "infra/roots.json" in script
    assert re.findall(r"infra/(?:azure|aws|terraform/argocd)[\w/-]*|\.tfstate", script) == []


def test_ignite_applies_the_roots_the_table_gives_it() -> None:
    paths = [path for path, row in _rows().items() if row["apply"] == "ignite"]
    assert paths
    scripts = "\n".join(f.read_text() for f in (ROOT / "scripts" / "lib").rglob("*.sh"))
    assert [p for p in paths if p not in scripts] == []


def test_azure_lock_file_lists_only_providers_the_root_needs() -> None:
    """ignite.sh runs init with a read-only lock. A provider listed there but not needed fails every new cluster (#4036)."""
    azure = ROOT / "infra" / "azure"
    locked = set(
        re.findall(
            r'^provider "registry\.terraform\.io/([^"]+)"', (azure / ".terraform.lock.hcl").read_text(), re.MULTILINE
        )
    )
    declared = {source.lower() for source in re.findall(r'source\s*=\s*"([^"]+)"', (azure / "versions.tf").read_text())}
    from_the_aks_module = {"hashicorp/random"}
    assert locked - declared - from_the_aks_module == set()


@pytest.mark.parametrize("caller", ["terraform-pr-plan.yml", "terraform-apply.yml"])
def test_every_caller_passes_the_plan_workflow_its_azure_inputs(caller: str) -> None:
    """A called workflow sees only the secrets its caller names; a missing one arrives empty (#4036)."""
    jobs = yaml.safe_load((ROOT / ".github" / "workflows" / caller).read_text())["jobs"]
    passed = [set(job["secrets"]) for job in jobs.values() if str(job.get("uses", "")).endswith("/terraform-plan.yml")]
    assert passed, f"{caller} no longer calls terraform-plan.yml"
    for names in passed:
        assert {"BACKUP_ALERT_EMAIL", "AKS_ALLOWED_IPS", "AKS_ADMIN_GROUP_ID"} <= names
