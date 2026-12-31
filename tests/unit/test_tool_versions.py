"""tools.versions is the one pin for the PATH tools hooks run, CI pins the same versions, and the
doctor fails when a hook's tool is missing or prints another version (#2979)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github/workflows"
DOCTOR = REPO_ROOT / "scripts/hooks-doctor.sh"

# Pinned for local use only: no workflow installs it, so there is nothing in CI to compare with.
LOCAL_ONLY = {"terraform-docs"}
# Version inputs of setup actions: action -> (tool, input).
ACTION_INPUTS = {
    "hashicorp/setup-terraform": ("terraform", "terraform_version"),
    "terraform-linters/setup-tflint": ("tflint", "tflint_version"),
    "azure/setup-helm": ("helm", "version"),
    "azure/setup-kubectl": ("kubectl", "version"),
}
# Versions written into a run step's download URL or install line.
RUN_PINS = {
    "kubeconform": r"yannh/kubeconform/releases/download/v?([\d.]+)/",
    "yq": r"mikefarah/yq/releases/download/v?([\d.]+)/",
    "kustomize": r"VERSION=\"?v?([\d.]+)\"?\s*\n[^\n]*kubernetes-sigs/kustomize",
    "uv": r"pip install uv==([\d.]+)",
}


def bare(version: str) -> str:
    return str(version).strip().strip("\"'").removeprefix("v")


def pinned() -> dict[str, tuple[str, str]]:
    """tools.versions as {tool: (version, version command)}."""
    tools = {}
    for line in (REPO_ROOT / "tools.versions").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        tool, version, command = line.split(maxsplit=2)
        assert tool not in tools, f"{tool} is pinned twice"
        tools[tool] = (version, command)
    return tools


def ci_pins() -> dict[str, set[tuple[str, str]]]:
    """Every version CI pins for a tool in tools.versions, with the file that pins it."""
    found: dict[str, set[tuple[str, str]]] = {}
    for wf in sorted(WORKFLOWS.glob("*.y*ml")):
        doc = yaml.safe_load(wf.read_text()) or {}
        for job in (doc.get("jobs") or {}).values():
            env = {**(doc.get("env") or {}), **(job.get("env") or {})}
            for step in job.get("steps") or []:
                action = str(step.get("uses", "")).split("@")[0]
                if action in ACTION_INPUTS:
                    tool, key = ACTION_INPUTS[action]
                    value = str((step.get("with") or {}).get(key, ""))
                    ref = re.fullmatch(r"\$\{\{\s*env\.(\w+)\s*\}\}", value)
                    if ref:
                        value = str({**env, **(step.get("env") or {})}[ref.group(1)])
                    if value:
                        found.setdefault(tool, set()).add((bare(value), wf.name))
                for tool, pattern in RUN_PINS.items():
                    for version in re.findall(pattern, str(step.get("run", ""))):
                        found.setdefault(tool, set()).add((bare(version), wf.name))
    # CI installs mkdocs from requirements.txt (pre-commit.yml, deploy.yml), not from a workflow line.
    mkdocs = re.search(r"^mkdocs==([\d.]+)$", (REPO_ROOT / "requirements.txt").read_text(), re.MULTILINE)
    if mkdocs:
        found.setdefault("mkdocs", set()).add((mkdocs.group(1), "requirements.txt"))
    return found


def test_every_ci_pinned_tool_has_the_version_in_tools_versions() -> None:
    ci = ci_pins()
    drift = [
        f"{tool}: tools.versions {version}, {where} {ci_version}"
        for tool, (version, _) in pinned().items()
        for ci_version, where in sorted(ci.get(tool, ()))
        if ci_version != bare(version)
    ]
    assert not drift, "CI and tools.versions pin different versions:\n" + "\n".join(drift)


def test_every_pinned_tool_is_checked_against_ci_or_marked_local_only() -> None:
    ci = ci_pins()
    unchecked = sorted(set(pinned()) - set(ci) - LOCAL_ONLY)
    assert not unchecked, f"no CI pin found for {unchecked}: fix the parser or add them to LOCAL_ONLY"
    assert not LOCAL_ONLY & set(ci), f"{LOCAL_ONLY & set(ci)} is pinned in CI now: drop it from LOCAL_ONLY"


def test_the_hook_tools_the_issue_named_are_pinned() -> None:
    assert {"terraform", "tflint", "terraform-docs", "mkdocs", "uv"} <= set(pinned())


def test_versions_are_bare() -> None:
    # One spelling, so `v?` in the doctor and a workflow reading the file both work.
    assert all(re.fullmatch(r"\d+(\.\d+)+", v) for v, _ in pinned().values()), pinned()


# ---------------------------------------------------------------------------------------------
# The doctor, on a PATH that holds only stubs and the few commands the script itself needs.


def stub(bin_dir: Path, name: str, output: str) -> None:
    path = bin_dir / name
    path.write_text(f"#!/bin/sh\necho '{output}'\n")
    path.chmod(0o755)


@pytest.fixture
def sandbox(tmp_path: Path) -> tuple[Path, Path]:
    repo, bin_dir = tmp_path / "repo", tmp_path / "bin"
    repo.mkdir()
    bin_dir.mkdir()
    for cmd in ("bash", "sh", "git", "grep", "sed", "head", "uname", "tr"):
        real = shutil.which(cmd)
        assert real, f"{cmd} is needed to run the doctor"
        (bin_dir / cmd).symlink_to(real)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "tools.versions").write_text(
        "# tool version command\nterraform 1.17.3 terraform version\ntflint 0.66.0 tflint --version\n"
    )
    return repo, bin_dir


def doctor(repo: Path, bin_dir: Path) -> subprocess.CompletedProcess[str]:
    env = {"PATH": str(bin_dir), "HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(
        ["bash", str(DOCTOR), "--tools"], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


def test_doctor_passes_when_every_hook_tool_matches(sandbox: tuple[Path, Path]) -> None:
    repo, bin_dir = sandbox
    stub(bin_dir, "terraform", "Terraform v1.17.3")
    stub(bin_dir, "tflint", "TFLint version 0.66.0")
    result = doctor(repo, bin_dir)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "ok       terraform 1.17.3" in result.stdout


def test_doctor_fails_on_a_missing_hook_tool(sandbox: tuple[Path, Path]) -> None:
    repo, bin_dir = sandbox
    stub(bin_dir, "terraform", "Terraform v1.17.3")
    result = doctor(repo, bin_dir)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "tflint not on PATH" in result.stdout
    assert "fix:" in result.stdout and "tflint/releases/download/v0.66.0/" in result.stdout


def test_doctor_fails_on_a_different_version(sandbox: tuple[Path, Path]) -> None:
    repo, bin_dir = sandbox
    stub(bin_dir, "terraform", "Terraform v1.15.8")
    stub(bin_dir, "tflint", "TFLint version 0.66.0")
    result = doctor(repo, bin_dir)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "version drift: terraform wants 1.17.3" in result.stdout
    assert "releases.hashicorp.com/terraform/1.17.3/" in result.stdout


def test_doctor_does_not_take_a_longer_version_for_the_pin(sandbox: tuple[Path, Path]) -> None:
    repo, bin_dir = sandbox
    stub(bin_dir, "terraform", "Terraform v1.17.30")
    stub(bin_dir, "tflint", "TFLint version 0.66.0")
    result = doctor(repo, bin_dir)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "version drift: terraform" in result.stdout


def makefile_recipe(target: str) -> str:
    text = (REPO_ROOT / "Makefile").read_text()
    match = re.search(rf"^{re.escape(target)}:.*\n((?:\t.*\n)+)", text, re.MULTILINE)
    assert match, f"no {target} target in the Makefile"
    return match.group(1)


@pytest.mark.parametrize("target", ["doctor", "dev-setup"])
def test_make_target_runs_the_tool_check(target: str) -> None:
    assert "scripts/hooks-doctor.sh --tools" in makefile_recipe(target)


def test_make_doctor_keeps_the_shift_left_doctor_and_fails_on_either() -> None:
    recipe = makefile_recipe("doctor")
    assert "scripts/shift-left.sh doctor" in recipe
    assert "exit $$rc" in recipe, "make doctor must fail when either check fails"
