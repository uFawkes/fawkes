"""The DevEx service's image build (#3177, slice 5e)."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github/workflows"


def _inputs() -> dict:
    return yaml.safe_load((WORKFLOWS / "devex-service-ci.yml").read_text())["jobs"]["golden-path"]["with"]


def test_the_build_names_the_service_and_its_manifests() -> None:
    build = _inputs()
    assert build["service-name"] == "fawkes-devex-service"
    assert build["image-name"] == "fawkes-devex-service"
    assert build["manifest-dir"] == "platform/apps/devex-service"


def test_the_image_builds_with_common_in_its_context() -> None:
    assert _inputs()["build-context"] == "services"
    steps = yaml.safe_load((WORKFLOWS / "reusable-python-service-golden-path.yml").read_text())["jobs"]["build"][
        "steps"
    ]
    (push,) = [s["with"] for s in steps if s["name"] == "Build and push"]
    # Services that set no context keep building from their own directory.
    assert push["context"] == "${{ inputs.build-context || format('services/{0}', inputs.service-name) }}"
    assert push["file"] == "services/${{ inputs.service-name }}/Dockerfile"
