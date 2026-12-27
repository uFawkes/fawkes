"""The scan, SBOM and signing steps cover every image in an index, and still take a single image (#3506).

Each test runs the pipeline's own scripts, with stand-ins for crane, trivy and cosign.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

TEKTON = Path(__file__).resolve().parents[2] / "platform/apps/tekton"
REPO = "ghcr.io/example/app"
INDEX, AMD64, ARM64 = (f"{REPO}@sha256:{c * 64}" for c in "abc")
SINGLE_MANIFEST = json.dumps({"config": {"digest": f"sha256:{'d' * 64}"}, "layers": [{"digest": f"sha256:{'e' * 64}"}]})
INDEX_MANIFEST = json.dumps({"manifests": [{"digest": i.split("@")[1]} for i in (AMD64, ARM64)]}, indent=1)


def task(name: str) -> dict:
    docs = yaml.safe_load_all((TEKTON / "golden-path-pipeline.yaml").read_text())
    pipeline = next(d for d in docs if d and d["kind"] == "Pipeline")
    return next(t for t in pipeline["spec"]["tasks"] if t["name"] == name)


def run(name: str, step: str, tmp: Path, stubs: dict[str, str], **params: str) -> subprocess.CompletedProcess:
    found = next(s for s in task(name)["taskSpec"]["steps"] if s["name"] == step)
    env = {e["name"]: e["value"] for e in found.get("env", []) if "value" in e}
    script = found["script"]
    values = {f"params.{k}": v for k, v in params.items()} | {
        "results.images.path": str(tmp / "images"),
        "workspaces.dockerconfig.path": "",
    }
    for key, value in values.items():
        script = script.replace(f"$({key})", value)
        env = {k: v.replace(f"$({key})", value) for k, v in env.items()}
    for folder in ("sbom", "trivy-ignore", "bin"):
        (tmp / folder).mkdir(exist_ok=True)
        script = script.replace(f" /{folder}/", f" {tmp}/{folder}/").replace(f'"/{folder}/', f'"{tmp}/{folder}/')
    for tool, body in ({"sleep": ":"} | stubs).items():
        (tmp / "bin" / tool).write_text(f"#!/bin/sh\n{body}\n")
        (tmp / "bin" / tool).chmod(0o755)
    env["PATH"] = f"{tmp / 'bin'}:{os.environ['PATH']}"
    return subprocess.run(["bash", "-c", script], check=False, env=env, capture_output=True, text=True, timeout=30)


def log(tmp: Path) -> list[str]:
    path = tmp / "calls"
    return path.read_text().splitlines() if path.exists() else []


@pytest.mark.parametrize(
    ("manifest", "expected"), [(SINGLE_MANIFEST, [INDEX]), (INDEX_MANIFEST, [AMD64, ARM64])], ids=["single", "index"]
)
def test_the_images_to_check_are_listed_by_digest(tmp_path: Path, manifest: str, expected: list[str]) -> None:
    done = run("scan-image", "list-images", tmp_path, {"crane": f"cat <<'M'\n{manifest}\nM"}, image=INDEX)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "images").read_text().split() == expected


def test_a_registry_that_is_not_ready_yet_is_asked_again(tmp_path: Path) -> None:
    """GHCR answered "not found" four seconds after an index was pushed (2026-12-27)."""
    crane = f"echo try >> {tmp_path}/calls\n[ $(wc -l < {tmp_path}/calls) -ge 3 ] || exit 1\necho '{SINGLE_MANIFEST}'"
    assert run("scan-image", "list-images", tmp_path, {"crane": crane}, image=INDEX).returncode == 0
    assert len(log(tmp_path)) == 3


@pytest.mark.parametrize("crane", ["echo 'not found' >&2; exit 1", "echo '{\"manifests\": []}'"])
def test_no_images_stops_the_pipeline(tmp_path: Path, crane: str) -> None:
    done = run("scan-image", "list-images", tmp_path, {"crane": crane}, image=INDEX)
    assert done.returncode != 0
    assert INDEX in done.stderr


@pytest.mark.parametrize("bad", [None, AMD64, ARM64], ids=["clean", "amd64", "arm64"])
def test_a_finding_in_either_image_fails_the_scan(tmp_path: Path, bad: str | None) -> None:
    (tmp_path / "images").write_text(f"{AMD64} {ARM64}")
    trivy = f'for last; do :; done\necho "$last" >> {tmp_path}/calls\n[ "$last" != "{bad}" ]'
    done = run("scan-image", "trivy-scan", tmp_path, {"trivy": trivy}, image=INDEX)
    assert (done.returncode == 0) is (bad is None), done.stderr
    assert log(tmp_path) == [AMD64, ARM64]  # both are reported, even when the first fails


def test_each_image_gets_its_own_sbom_attestation(tmp_path: Path) -> None:
    images = f"{AMD64} {ARM64}"
    trivy = 'while [ $# -gt 1 ]; do [ "$1" = --output ] && out=$2; shift; done\necho "sbom of $1" > "$out"'
    done = run("sign-and-sbom", "sbom", tmp_path, {"trivy": trivy}, image=INDEX, images=images)
    assert done.returncode == 0, done.stderr
    cosign = (
        'while [ $# -gt 1 ]; do [ "$1" = --predicate ] && file=$2; shift; done\n'
        f'echo "$1 has $(cat "$file")" >> {tmp_path}/calls'
    )
    done = run("sign-and-sbom", "attest", tmp_path, {"cosign": cosign}, image=INDEX, images=images)
    assert done.returncode == 0, done.stderr
    assert log(tmp_path) == [f"{i} has sbom of {i}" for i in (AMD64, ARM64)]


@pytest.mark.parametrize(("step", "tool"), [("sbom", "trivy"), ("attest", "cosign")])
def test_one_failed_image_stops_the_signing_task(tmp_path: Path, step: str, tool: str) -> None:
    stub = f'for last; do :; done\n[ "$last" != "{AMD64}" ]'
    done = run("sign-and-sbom", step, tmp_path, {tool: stub}, image=INDEX, images=f"{AMD64} {ARM64}")
    assert done.returncode != 0


def test_an_empty_image_list_is_not_signed_without_an_sbom(tmp_path: Path) -> None:
    assert run("sign-and-sbom", "sbom", tmp_path, {"trivy": ":"}, image=INDEX, images="").returncode != 0


def test_signing_covers_the_index_and_the_images_in_it() -> None:
    signing = task("sign-and-sbom")
    assert {"name": "images", "value": "$(tasks.scan-image.results.images)"} in signing["params"]
    (sign,) = [s for s in signing["taskSpec"]["steps"] if s["name"] == "sign"]
    assert "--recursive" in sign["args"]
    assert sign["args"][-1] == "$(params.image)"


def test_a_build_cannot_take_all_the_memory_of_its_node() -> None:
    build = yaml.safe_load((TEKTON / "buildpacks-build-task.yaml").read_text())["spec"]
    for step in build["steps"]:
        assert {"cpu", "memory"} <= step["computeResources"]["limits"].keys(), step["name"]
