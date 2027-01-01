"""Change lead time for a golden-path service: a pull request's first commit to its production sync (#3671).

docs/ai-sdlc/dora-lead-time/plan.md, batch 2. The owner chose the start (L1: the first commit of the pull request)
and the first service (L2: python-fawkes-path). The end is the first time Argo CD finished syncing the service's
production app to an image that contains the change. The image tag is the short SHA of a commit on the service's
`main` (platform/apps/tekton/golden-path-pipeline.yaml), so a sync deploys every change merged up to that commit.

This module only calculates. `GitHubCollector.read_lead_time_inputs()` reads the pull requests and main's history;
reading the production syncs is not built yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

LEAD_TIME_SERVICES = ("python-fawkes-path", "invoices-fawkes-path")
"""Services measured (L2). platform/apps/dora-metrics/rbac.yaml must name each one's production Application."""


@dataclass(frozen=True)
class Change:
    """One merged pull request of the service."""

    pr: str
    merge_sha: str
    """The commit the pull request made on main."""
    first_commit_at: datetime
    """When the pull request's first commit was made (L1)."""


@dataclass(frozen=True)
class ProdSync:
    """Argo CD finished syncing the production app to this image tag."""

    image_tag: str
    synced_at: datetime
    baseline: bool = False
    """Earlier syncs are unknown: what it had deployed counts as deployed, but is not timed."""


@dataclass
class LeadTimes:
    lead_times: dict[str, timedelta] = field(default_factory=dict)
    waiting: list[str] = field(default_factory=list)
    """Merged but not yet in production: left out of the lead time, never counted as zero."""


def _position(main_shas: list[str], tag: str) -> int:
    matches = [i for i, sha in enumerate(main_shas) if sha.startswith(tag)]
    if len(matches) != 1:
        raise ValueError(f"image tag {tag} matches {len(matches)} commits on main, not one")
    return matches[0]


def lead_times(main_shas: list[str], changes: list[Change], syncs: list[ProdSync]) -> LeadTimes:
    """Lead time per change. `main_shas` is main's history oldest first.

    A sync deploys every change merged at or before its commit. Each change counts once, at the first sync that
    reaches it: a rollback to an older image, and a later redeploy of one already seen, add nothing.
    """
    merged_at = {c.pr: main_shas.index(c.merge_sha) for c in changes}
    result = LeadTimes()
    deployed_up_to = -1
    for s in sorted(syncs, key=lambda s: s.synced_at):
        position = _position(main_shas, s.image_tag)
        if position <= deployed_up_to:
            continue
        for c in changes:
            if not s.baseline and deployed_up_to < merged_at[c.pr] <= position:
                result.lead_times[c.pr] = s.synced_at - c.first_commit_at
        deployed_up_to = position
    result.waiting = [c.pr for c in changes if merged_at[c.pr] > deployed_up_to]
    return result
