"""A scaffolded service runs on amd64 and arm64 nodes (#3506).

Scaffolded services are built for both architectures by the GitHub triggers (#3886), so their
GitOps skeletons must not pin pods to one. A pinned pod would stay Pending on an arm64-only pool.
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKELETONS = sorted((ROOT / "templates").glob("*/gitops-skeleton/base/deployment.yaml"))


def test_the_three_language_skeletons_are_found() -> None:
    names = {path.parts[-4] for path in SKELETONS}
    assert {"python-service", "java-service", "nodejs-service"} <= names


@pytest.mark.parametrize("path", SKELETONS, ids=lambda p: p.parts[-4])
def test_skeleton_deployment_has_no_architecture_pin(path: Path) -> None:
    assert "kubernetes.io/arch" not in path.read_text(), path.relative_to(ROOT)
