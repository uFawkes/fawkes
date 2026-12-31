"""ignite.sh runs in a pinned tools image with no cloud credentials in it (#2415, ADR-040).

Docker is not needed here: these checks read tools/ignite/Dockerfile, the Makefile and the workflow.
CI builds the image and runs the stubbed dry run (.github/workflows/ignite-tools-image.yml).
"""

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO_ROOT / "tools/ignite/Dockerfile"
WORKFLOW = REPO_ROOT / ".github/workflows/ignite-tools-image.yml"

# Packages from Azure Linux's signed repositories, or already in the base image, at name-version-release.
RPM_PINS = ["AZURE_CLI", "JQ", "OPENSSL", "GAWK", "HTTPD_TOOLS", "KUBELOGIN"]
# Downloaded binaries, at the same version as tools.versions.
DOWNLOAD_PINS = {"TERRAFORM": "terraform", "KUBECTL": "kubectl"}


def dockerfile() -> str:
    assert DOCKERFILE.is_file(), f"{DOCKERFILE.relative_to(REPO_ROOT)} is missing"
    return DOCKERFILE.read_text()


def build_args() -> dict[str, str]:
    return dict(re.findall(r"^ARG (\w+)=(\S+)$", dockerfile(), re.MULTILINE))


def tools_versions() -> dict[str, str]:
    lines = (REPO_ROOT / "tools.versions").read_text().splitlines()
    return {line.split()[0]: line.split()[1] for line in lines if line.strip() and not line.startswith("#")}


def makefile_recipe(target: str) -> str:
    text = (REPO_ROOT / "Makefile").read_text()
    match = re.search(rf"^{re.escape(target)}:.*\n((?:\t.*\n)+)", text, re.MULTILINE)
    assert match, f"no {target} target in the Makefile"
    return match.group(1)


def test_base_image_is_pinned_by_digest() -> None:
    bases = re.findall(r"^FROM\s+(\S+)", dockerfile(), re.MULTILINE)
    assert len(bases) == 1, bases
    assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", bases[0]), bases[0]


@pytest.mark.parametrize("name", RPM_PINS)
def test_package_is_pinned_and_checked_at_its_exact_release(name: str) -> None:
    version = build_args().get(f"{name}_VERSION", "")
    assert re.fullmatch(r"\d+(\.\d+)+-\d+\.azl3", version), f"{name}_VERSION={version!r}"
    package = name.lower().replace("_", "-")
    assert f'"{package}-${{{name}_VERSION}}"' in dockerfile(), f"rpm -q must check {package} at that release"


@pytest.mark.parametrize("name", sorted(DOWNLOAD_PINS))
def test_downloaded_tool_matches_tools_versions(name: str) -> None:
    assert build_args().get(f"{name}_VERSION") == tools_versions()[DOWNLOAD_PINS[name]]


def test_every_download_is_checked_against_a_sha256_for_each_arch() -> None:
    text = dockerfile()
    downloads = re.findall(r"curl -fsSLo (\S+) ", text)
    assert sorted(downloads) == ["kubectl", "terraform.zip"], downloads
    assert text.count("sha256sum -c") == len(downloads)
    for arch in ("amd64", "arm64"):
        line = re.search(rf"^\s*{arch}\) (.*);;", text, re.MULTILINE)
        assert line, f"no checksums for {arch}"
        assert len(re.findall(r"=[0-9a-f]{64}\b", line.group(1))) == len(downloads), line.group(1)


def test_the_build_fails_when_a_tool_prints_another_version() -> None:
    text = dockerfile()
    assert 'grep -qx "Terraform v${TERRAFORM_VERSION}"' in text
    assert 'grep -qx "Client Version: v${KUBECTL_VERSION}"' in text
    assert re.search(r"^\s*rpm -q ", text, re.MULTILINE), "rpm -q must check the pinned packages"


def test_every_tool_ignite_needs_on_azure_is_in_the_image() -> None:
    prereqs = (REPO_ROOT / "scripts/lib/prereqs.sh").read_text()
    needed = set(re.search(r"tools=\(([^)]*)\)", prereqs).group(1).split())  # type: ignore[union-attr]
    # az from the azure provider; the rest are called on a real Azure run.
    needed |= {"az", "kubelogin", "awk", "htpasswd", "curl"}
    checked = set(re.search(r"for tool in ([^;]+); do command -v", dockerfile()).group(1).split())  # type: ignore[union-attr]
    assert needed <= checked, f"not checked in the image: {sorted(needed - checked)}"


def test_no_credentials_or_cloud_config_in_the_image() -> None:
    text = dockerfile()
    assert not re.search(r"^\s*(COPY|ADD)\b", text, re.MULTILINE), "nothing from the host goes into the image"
    names = re.findall(r"^(?:ARG|ENV)\s+(\w+)", text, re.MULTILINE)
    secretish = r"SECRET|TOKEN|PASSWORD|CREDENTIAL|^ARM_|^AZURE_CLIENT|^AWS_|^GOOGLE_|KUBECONFIG"
    assert not [n for n in names if re.search(secretish, n)], names
    assert "az login" not in text and ".kube/config" not in text


def test_the_image_runs_as_a_non_root_user_by_default() -> None:
    # Trivy DS-0002: the last USER must be a non-root numeric id, so a plain docker run is not root.
    users = re.findall(r"^USER\s+(\S+)", dockerfile(), re.MULTILINE)
    assert users, "the Dockerfile sets no USER"
    uid = users[-1].split(":")[0]
    assert uid.isdigit() and int(uid) > 10000, users[-1]


def test_make_ignite_image_builds_the_dockerfile() -> None:
    assert "docker build -t $(IGNITE_IMAGE) tools/ignite" in makefile_recipe("ignite-image")


def test_make_ignite_docker_runs_ignite_in_the_image() -> None:
    head = re.search(r"^ignite-docker:(.*)$", (REPO_ROOT / "Makefile").read_text(), re.MULTILINE)
    assert head and "ignite-image" in head.group(1) and "##" in head.group(1)
    recipe = makefile_recipe("ignite-docker")
    assert "docker run --rm" in recipe and '-v "$(CURDIR):/workspace"' in recipe
    assert "$(IGNITE_IMAGE) bash scripts/ignite.sh $(IGNITE_ARGS)" in recipe
    # Credentials reach the container only at run time, through mounts a caller can empty.
    assert "$(IGNITE_MOUNTS)" in recipe and "-e ARM_" not in recipe


def test_make_targets_are_phony() -> None:
    phony = re.search(r"^\.PHONY:(.*)$", (REPO_ROOT / "Makefile").read_text(), re.MULTILINE)
    assert phony and {"ignite-image", "ignite-docker"} <= set(phony.group(1).split())


def test_ci_builds_the_image_and_dry_runs_ignite_offline_with_stubs() -> None:
    assert WORKFLOW.is_file(), "no workflow builds the image"
    doc = yaml.safe_load(WORKFLOW.read_text())
    paths = (doc.get("on") or doc[True])["pull_request"]["paths"]  # PyYAML reads `on` as True
    assert "tools/ignite/**" in paths and "scripts/lib/**" in paths
    (job,) = doc["jobs"].values()
    assert job["timeout-minutes"] <= 30
    steps = job["steps"]
    assert steps[0]["name"] == "job-start" and steps[-1]["name"] == "job-finish"
    uses = [step["uses"] for step in steps if "uses" in step]
    assert all(re.fullmatch(r"[\w/-]+@[0-9a-f]{40}", u) for u in uses), uses
    # The repo's style: the SHA, then the version it is, as a comment.
    assert len(re.findall(r"uses: \S+@[0-9a-f]{40} # v\d", WORKFLOW.read_text())) == len(uses)
    runs = "\n".join(step.get("run", "") for step in steps)
    assert "make ignite-image" in runs and "make ignite-docker" in runs
    assert "--network none" in runs and "--dry-run" in runs
    assert '"$stubs/az"' in runs and '"$stubs/terraform"' in runs
