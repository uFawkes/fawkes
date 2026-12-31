"""Production syncs for change lead time (#3671, docs/ai-sdlc/dora-lead-time/plan.md, batch 2).

Argo CD's `status.history` gives each sync's gitops revision and finish time. The image tag is what
overlays/prod pinned at that revision, or, before production had its own pin, what base/ named.

Argo CD keeps only the last few syncs (`revisionHistoryLimit`, 10 by default), so a caller must read often
enough to see each one. Reading the Application and the gitops files is the caller's.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import yaml

from .lead_time import ProdSync

PROD_KUSTOMIZATION = "overlays/prod/kustomization.yaml"
BASE_DEPLOYMENT = "base/deployment.yaml"

ReadFile = Callable[[str, str], str]
"""(gitops revision, path) to the file's text. It raises if it can't read."""


def _image_tag(revision: str, image: str, read_file: ReadFile) -> str:
    kustomization = yaml.safe_load(read_file(revision, PROD_KUSTOMIZATION))
    for pin in kustomization.get("images", []):
        if pin["name"] == image and pin.get("newTag"):
            return str(pin["newTag"])
    for line in read_file(revision, BASE_DEPLOYMENT).splitlines():
        key, _, value = line.strip().removeprefix("- ").partition(" ")
        if key == "image:" and value.startswith(f"{image}:"):
            return value.removeprefix(f"{image}:")
    raise ValueError(f"gitops revision {revision} names no tag for {image}")


def prod_syncs(application: dict, image: str, read_file: ReadFile) -> list[ProdSync]:
    """The production app's syncs, as lead_times() takes them. `application` is the Argo CD Application."""
    history = application.get("status", {}).get("history")
    if not history:
        raise ValueError("the production Application has no sync history")
    # The oldest sync only sets a starting point. If its id is above 0, Argo CD dropped older syncs that may have
    # shipped its changes. If it is 0, it is the first-ever production sync, which carried months of history: the
    # owner chose to time nothing from it (#3671, 29 Dec 2026).
    return [
        ProdSync(
            image_tag=_image_tag(entry["revision"], image, read_file),
            synced_at=datetime.fromisoformat(entry["deployedAt"]),
            baseline=position == 0,
        )
        for position, entry in enumerate(history)
    ]
