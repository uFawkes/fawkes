"""The pipeline scaffolded services run doesn't reuse cached OS-package layers either (#2951, #1808, #4048)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKELETONS = [ROOT / "platform/apps/tekton/golden-path-pipeline.yaml"]


def test_skeletons_were_found() -> None:
    """Guards the list: the parametrised test below is vacuous without files."""
    assert all(p.is_file() for p in SKELETONS)


@pytest.mark.parametrize("path", SKELETONS, ids=lambda p: p.name)
def test_skeleton_build_does_not_use_the_layer_cache(path: Path) -> None:
    """A cached `apt-get upgrade` layer keeps CVEs the mirror has already fixed."""
    assert "--cache=true" not in path.read_text()
