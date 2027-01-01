"""The DevEx service builds on Alpine and takes OS fixes at build time (#3177).

On Debian the first image had 61 high or critical findings with a fix, and the publish scan fails on any.
"""

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).resolve().parents[2] / "services/fawkes-devex-service/Dockerfile").read_text()


def test_the_image_builds_on_a_pinned_alpine_python() -> None:
    bases = re.findall(r"^FROM (\S+)", DOCKERFILE, re.MULTILINE)
    assert bases, "no FROM"
    for base in bases:
        assert re.fullmatch(r"python:3\.13\.\d+-alpine3\.\d+", base), base


def test_the_shipped_stage_applies_os_updates_and_drops_pip() -> None:
    shipped = re.split(r"^FROM .*$", DOCKERFILE, flags=re.MULTILINE)[-1]
    assert "apk upgrade --no-cache" in shipped
    # pip bundles its own packages, which the scan reports although nothing loads them.
    assert "pip uninstall -y pip" in shipped
