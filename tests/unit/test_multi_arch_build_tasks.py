"""Step 1 of docs/ai-sdlc/golden-path-multi-arch/plan.md: one build per architecture, joined by digest (#3506).

The scripts run for real, with Tekton's variables filled in and stand-ins for git, uname and crane.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

TEKTON = Path(__file__).resolve().parents[2] / "platform/apps/tekton"
SHA = "a" * 40
AMD64, ARM64, INDEX = (f"sha256:{c * 64}" for c in "123")
IMAGE = "ghcr.io/paruff/app:abc1234"


def task(name: str) -> dict:
    (doc,) = [d for d in yaml.safe_load_all((TEKTON / f"{name}-task.yaml").read_text()) if d]
    return doc["spec"]


def run_step(name: str, step: str, tmp: Path, stubs: dict[str, str], **values: str) -> subprocess.CompletedProcess:
    """Run one step's script. `values` are Tekton variables, with __ for a dot and _ for a dash."""
    spec = task(name)
    found = next(s for s in spec["steps"] if s["name"] == step)
    script = found["script"]
    variables = {f"params.{p['name']}": p.get("default", "") for p in spec["params"]}
    variables |= {k.replace("__", ".").replace("_", "-"): v for k, v in values.items()}
    declared = spec.get("stepTemplate", {}).get("env", []) + found.get("env", [])
    env = {e["name"]: e["value"] for e in declared}
    for key, value in variables.items():
        script = script.replace(f"$({key})", value)
        env = {k: v.replace(f"$({key})", value) for k, v in env.items()}
    assert not re.findall(r"\$\((?:params|workspaces|results)\.[^)]*\)", script + " ".join(env.values()))
    script = script.replace("/app-source", str(tmp / "app-source"))
    bin_dir = tmp / "bin"
    bin_dir.mkdir(exist_ok=True)
    for tool, body in stubs.items():
        (bin_dir / tool).write_text(f"#!/bin/sh\n{body}\n")
        (bin_dir / tool).chmod(0o755)
    (tmp / "app-source").mkdir(exist_ok=True)
    env |= {"PATH": f"{bin_dir}:{os.environ['PATH']}", "CNB_USER_ID": "1001", "CNB_GROUP_ID": "1001"}
    return subprocess.run(["bash", "-c", script], check=False, env=env, capture_output=True, text=True, timeout=30)


def prepare(tmp: Path, machine: str = "x86_64", **values: str) -> subprocess.CompletedProcess:
    log = tmp / "calls"
    stubs = {
        "uname": f"echo {machine}",
        "git": f'echo "git $*" >> {log}',
        "chown": f'echo "chown $*" >> {log}',
    }
    unbound = {
        "workspaces__source__path": "",
        "workspaces__source__bound": "false",
        "workspaces__dockerconfig__path": "",
    }
    return run_step("buildpacks-build", "prepare", tmp, stubs, **(unbound | values))


def calls(tmp: Path) -> str:
    return (tmp / "calls").read_text() if (tmp / "calls").exists() else ""


def test_build_clones_the_exact_commit_without_the_shared_volume(tmp_path: Path) -> None:
    """The source volume attaches to one node, so a build on another node cannot use it."""
    result = prepare(tmp_path, params__repo_url="https://github.com/o/r.git", params__revision=SHA)
    assert result.returncode == 0, result.stderr
    assert "https://github.com/o/r.git" in calls(tmp_path)
    assert f"fetch --depth 1 origin {SHA}" in calls(tmp_path)
    source = next(w for w in task("buildpacks-build")["workspaces"] if w["name"] == "source")
    assert source["optional"] is True


def test_build_from_the_workspace_still_clones_nothing(tmp_path: Path) -> None:
    source = str(tmp_path / "src")
    result = prepare(tmp_path, workspaces__source__path=source, workspaces__source__bound="true")
    assert result.returncode == 0, result.stderr
    assert "git" not in calls(tmp_path)
    assert source in calls(tmp_path)


@pytest.mark.parametrize("revision", ["", "main", "abc1234", SHA + "; id"])
def test_clone_needs_a_full_commit_sha(tmp_path: Path, revision: str) -> None:
    """Two builds of a branch name could build two different commits."""
    result = prepare(tmp_path, params__repo_url="https://github.com/o/r.git", params__revision=revision)
    assert result.returncode != 0
    assert "full commit SHA" in result.stderr
    assert calls(tmp_path) == ""


def test_build_without_any_source_is_refused(tmp_path: Path) -> None:
    result = prepare(tmp_path)
    assert result.returncode != 0
    assert "no source" in result.stderr


@pytest.mark.parametrize(
    ("machine", "arch", "ok"),
    [("x86_64", "amd64", True), ("aarch64", "arm64", True), ("x86_64", "arm64", False), ("aarch64", "amd64", False)],
)
def test_build_stops_at_once_on_the_wrong_architecture(tmp_path: Path, machine: str, arch: str, ok: bool) -> None:
    result = prepare(
        tmp_path, machine, params__repo_url="https://github.com/o/r.git", params__revision=SHA, params__arch=arch
    )
    assert (result.returncode == 0) is ok, result.stderr
    if not ok:
        assert f"wants {arch}" in result.stderr
        assert calls(tmp_path) == ""


def test_create_builds_from_the_clone_when_there_is_one() -> None:
    create = next(s for s in task("buildpacks-build")["steps"] if s["name"] == "create")["script"]
    assert '-app="$app"' in create
    assert "app=/app-source" in create


def index(tmp: Path, amd64_arch: str = "amd64", **values: str) -> subprocess.CompletedProcess:
    (tmp / "result").touch()
    crane = f"""echo "crane $*" >> {tmp / "calls"}
case "$1 $2" in
  "config ghcr.io/paruff/app@{AMD64}") echo '{{"architecture":"{amd64_arch}","os":"linux"}}' ;;
  "config ghcr.io/paruff/app@{ARM64}") echo '{{"architecture":"arm64","os":"linux"}}' ;;
  "index append") echo "ghcr.io/paruff/app@{INDEX}" ;;
  *) exit 1 ;;
esac"""
    defaults = {
        "params__image": IMAGE,
        "params__amd64_digest": AMD64,
        "params__arm64_digest": ARM64,
        "results__digest__path": str(tmp / "result"),
        "workspaces__source__path": "",
        "workspaces__dockerconfig__path": "",
    }
    return run_step("image-index", "index", tmp, {"crane": crane}, **(defaults | values))


def test_index_joins_both_images_by_digest_and_returns_the_index_digest(tmp_path: Path) -> None:
    result = index(tmp_path)
    assert result.returncode == 0, result.stderr
    append = next(c for c in calls(tmp_path).splitlines() if "index append" in c)
    assert f"-m ghcr.io/paruff/app@{AMD64}" in append and f"-m ghcr.io/paruff/app@{ARM64}" in append
    assert f"-t {IMAGE}" in append
    assert (tmp_path / "result").read_text() == INDEX


def test_index_digest_can_go_to_the_file_the_pipeline_reads(tmp_path: Path) -> None:
    result = index(tmp_path, workspaces__source__path=str(tmp_path), params__digest_file=".fawkes-image-digest")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / ".fawkes-image-digest").read_text() == INDEX


def test_index_refuses_an_image_of_the_wrong_architecture(tmp_path: Path) -> None:
    """Two arm64 images under one tag would leave amd64 nodes with nothing to run."""
    result = index(tmp_path, amd64_arch="arm64")
    assert result.returncode != 0
    assert "is arm64, not amd64" in result.stderr
    assert "index append" not in calls(tmp_path)


@pytest.mark.parametrize("digest", ["", "latest", "sha256:abc"])
def test_index_refuses_anything_but_a_digest(tmp_path: Path, digest: str) -> None:
    result = index(tmp_path, params__arm64_digest=digest)
    assert result.returncode != 0
    assert "not an image digest" in result.stderr
    assert calls(tmp_path) == ""


def test_index_task_is_synced_and_its_image_is_pinned() -> None:
    kustomization = yaml.safe_load((TEKTON / "kustomization.yaml").read_text())
    assert "image-index-task.yaml" in kustomization["resources"]
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", s["image"]) for s in task("image-index")["steps"])


def flaky_index(tmp: Path, failing: str, times: int) -> subprocess.CompletedProcess:
    """The index step, with a registry that refuses the call starting `failing` the first `times` times."""
    (tmp / "result").touch()
    count = tmp / "failures"
    crane = f"""echo "crane $*" >> {tmp / "calls"}
case "$*" in
  "{failing}"*)
    n=$(cat {count} 2> /dev/null || echo 0)
    if [ "$n" -lt {times} ]; then echo $((n + 1)) > {count}; echo "MANIFEST_UNKNOWN" >&2; exit 1; fi ;;
esac
case "$1 $2" in
  "config ghcr.io/paruff/app@{AMD64}") echo '{{"architecture":"amd64"}}' ;;
  "config ghcr.io/paruff/app@{ARM64}") echo '{{"architecture":"arm64"}}' ;;
  "index append") echo "ghcr.io/paruff/app@{INDEX}" ;;
esac"""
    values = {
        "params__image": IMAGE,
        "params__amd64_digest": AMD64,
        "params__arm64_digest": ARM64,
        "results__digest__path": str(tmp / "result"),
        "workspaces__source__path": "",
        "workspaces__dockerconfig__path": "",
    }
    stubs = {"crane": crane, "sleep": f'echo "sleep $*" >> {tmp / "calls"}'}
    return run_step("image-index", "index", tmp, stubs, **values)


@pytest.mark.parametrize("failing", [f"config ghcr.io/paruff/app@{ARM64}", "index append"])
def test_index_waits_and_tries_again_when_the_registry_does_not_have_the_image_yet(
    tmp_path: Path, failing: str
) -> None:
    """GHCR answered MANIFEST_UNKNOWN for an arm64 image pushed seconds before (2026-12-31)."""
    result = flaky_index(tmp_path, failing, times=2)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "result").read_text() == INDEX
    assert [c for c in calls(tmp_path).splitlines() if c.startswith("sleep")] == ["sleep 5", "sleep 10"]


def test_index_gives_up_on_an_image_that_never_appears(tmp_path: Path) -> None:
    result = flaky_index(tmp_path, f"config ghcr.io/paruff/app@{ARM64}", times=99)
    assert result.returncode != 0
    assert "MANIFEST_UNKNOWN" in result.stderr
    assert "index append" not in calls(tmp_path)
    assert [c for c in calls(tmp_path).splitlines() if c.startswith("sleep")] == ["sleep 5", "sleep 10", "sleep 20"]
