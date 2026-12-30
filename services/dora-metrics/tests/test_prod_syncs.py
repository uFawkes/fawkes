"""Production syncs for change lead time (#3671): Argo CD's history plus the gitops repo at each revision.

The history entries are trimmed from the python-fawkes-path-prod Application on fawkes-dev-aks, read on 2026-12-29.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.lead_time import Change, ProdSync, lead_times
from app.prod_syncs import prod_syncs

IMAGE = "ghcr.io/paruff/python-fawkes-path"
PINNED = "9e0754121808b350236be2de9ce3488e6b09a305"
UNPINNED = "54b0a607c3a7abdf1f3408e572548d9c354b2366"

FILES = {
    (PINNED, "overlays/prod/kustomization.yaml"): f'images:\n  - name: {IMAGE}\n    newTag: "21bf891"\n',
    # Before production had its own pin it ran whatever base/ named.
    (UNPINNED, "overlays/prod/kustomization.yaml"): "resources:\n  - ../../base\n",
    (UNPINNED, "base/deployment.yaml"): f"spec:\n  containers:\n    - image: {IMAGE}:10c2f32\n",
}


def _application(*entries: tuple[str, str]) -> dict:
    return {"status": {"history": [{"revision": rev, "deployedAt": at} for rev, at in entries]}}


def _read(revision: str, path: str) -> str:
    return FILES[(revision, path)]


def test_a_sync_carries_the_tag_the_prod_overlay_pinned_at_that_revision() -> None:
    syncs = prod_syncs(_application((PINNED, "2026-12-26T20:57:21Z")), IMAGE, _read)
    assert syncs == [
        ProdSync(image_tag="21bf891", synced_at=datetime(2026, 12, 26, 20, 57, 21, tzinfo=UTC), baseline=True)
    ]


def test_without_a_prod_pin_the_tag_comes_from_the_base() -> None:
    assert [s.image_tag for s in prod_syncs(_application((UNPINNED, "2026-12-16T14:49:16Z")), IMAGE, _read)] == [
        "10c2f32"
    ]


@pytest.mark.parametrize("application", [{}, {"status": {}}, {"status": {"history": []}}])
def test_an_application_with_no_history_is_an_error(application: dict) -> None:
    with pytest.raises(ValueError, match="no sync history"):
        prod_syncs(application, IMAGE, _read)


def test_a_revision_that_names_no_tag_for_the_image_is_an_error() -> None:
    with pytest.raises(ValueError, match=UNPINNED):
        prod_syncs(_application((UNPINNED, "2026-12-16T14:49:16Z")), "ghcr.io/paruff/other", _read)


@pytest.mark.parametrize("first_id", [0, 3])
def test_the_oldest_sync_only_sets_a_starting_point(first_id: int) -> None:
    # Id 3: what it deployed may have shipped in a sync that is gone. Id 0, the first-ever production sync, carried
    # months of history (owner, #3671, 29 Dec 2026). Either way its date would inflate the lead time.
    application = _application((UNPINNED, "2026-12-16T14:49:16Z"), (PINNED, "2026-12-26T20:57:21Z"))
    for offset, entry in enumerate(application["status"]["history"]):
        entry["id"] = first_id + offset
    started = datetime(2026, 12, 1, tzinfo=UTC)
    changes = [Change("1", "10c2f32" + "0" * 33, started), Change("2", "21bf891" + "0" * 33, started)]
    result = lead_times([c.merge_sha for c in changes], changes, prod_syncs(application, IMAGE, _read))
    assert sorted(result.lead_times) == ["2"]
    assert result.waiting == []
