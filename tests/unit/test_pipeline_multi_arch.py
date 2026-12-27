"""`multi-arch` swaps the one build for a build per architecture, joined into one image (#3506)."""

from pathlib import Path

import pytest
import yaml

TEKTON = Path(__file__).resolve().parents[2] / "platform/apps/tekton"
ON = {"input": "$(params.multi-arch)", "operator": "in", "values": ["true"]}
OFF = ON | {"operator": "notin"}
SINGLE, ARCHES = "build-with-buildpacks", ["amd64", "arm64"]


def pipeline() -> dict:
    docs = yaml.safe_load_all((TEKTON / "golden-path-pipeline.yaml").read_text())
    return next(d for d in docs if d and d["kind"] == "Pipeline")["spec"]


def task(name: str) -> dict:
    return next(t for t in pipeline()["tasks"] if t["name"] == name)


def params(name: str) -> dict[str, str]:
    return {p["name"]: p["value"] for p in task(name)["params"]}


def test_it_is_off_unless_asked_for() -> None:
    (param,) = [p for p in pipeline()["params"] if p["name"] == "multi-arch"]
    assert param["default"] == "false"


def test_a_run_uses_one_way_of_building_or_the_other() -> None:
    assert OFF in task(SINGLE)["when"]
    for name in ("build-amd64", "build-arm64", "join-images"):
        assert ON in task(name)["when"], name


@pytest.mark.parametrize("arch", ARCHES)
def test_each_build_can_run_on_a_node_without_the_source_volume(arch: str) -> None:
    build = task(f"build-{arch}")
    assert build["taskRef"] == {"name": "buildpacks-build"}
    assert [w["name"] for w in build["workspaces"]] == ["dockerconfig"]
    given = params(f"build-{arch}")
    assert given["arch"] == arch
    assert given["repo-url"] == "$(params.repo-url)"
    assert given["revision"] == "$(tasks.fetch-source.results.sha)"
    assert given["image"] == f"$(params.image-name):$(tasks.fetch-source.results.short-sha)-{arch}"


@pytest.mark.parametrize("arch", ARCHES)
def test_each_build_waits_for_the_same_gates_and_uses_the_same_settings(arch: str) -> None:
    assert task(f"build-{arch}")["runAfter"] == task(SINGLE)["runAfter"]
    assert params(f"build-{arch}")["build-env"] == params(SINGLE)["build-env"]
    languages = [w for w in task(SINGLE)["when"] if w["input"] == "$(params.language)"]
    assert [w for w in task(f"build-{arch}")["when"] if w["input"] == "$(params.language)"] == languages


def test_the_joined_image_takes_the_place_of_the_single_one() -> None:
    assert task("join-images")["taskRef"] == {"name": "image-index"}
    given = params("join-images")
    assert given["image"] == params(SINGLE)["image"]
    assert given["digest-file"] == params(SINGLE)["digest-file"]
    for arch in ARCHES:
        assert given[f"{arch}-digest"] == f"$(tasks.build-{arch}.results.digest)"
    assert {SINGLE, "join-images"} <= set(task("build-and-push")["runAfter"])


def test_the_builds_get_the_commit_that_was_tested() -> None:
    fetch = task("fetch-source")["taskSpec"]
    assert "sha" in [r["name"] for r in fetch["results"]]
    assert "git rev-parse HEAD" in fetch["steps"][0]["script"]
