"""The path of each change through the six stages, from dated events (#3177, AC-CP-05).

A change is one pull request into main. It enters a stage when that stage's event happens, so the time in a stage
runs until the next one is entered: "Deploy to staging" lasts from the staging sync to the production sync.
This module only calculates; sources.py reads the events.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

WORK_ITEM = "Work item"
COMMIT = "Commit"
PULL_REQUEST = "Pull request"
BUILD = "Build"
STAGING = "Deploy to staging"
PRODUCTION = "Promotion to production"


@dataclass(frozen=True)
class Change:
    """One pull request into main, open or merged."""

    number: int
    title: str
    issue_created_at: datetime | None
    """When the oldest issue it closes was opened; None if it closes none."""
    first_commit_at: datetime
    opened_at: datetime
    merged_at: datetime | None
    merge_sha: str | None
    """The commit it made on main; None while it is open."""


@dataclass(frozen=True)
class Build:
    """A pipeline run of one commit."""

    revision: str
    started_at: datetime


@dataclass(frozen=True)
class Sync:
    """Argo CD finished syncing an environment to this image tag, the short SHA of a commit on main."""

    image_tag: str
    synced_at: datetime


@dataclass(frozen=True)
class Path:
    number: int
    title: str
    entered: dict[str, datetime]
    """When it entered each stage it has reached, in stage order."""


def _position(main_shas: list[str], tag: str) -> int:
    matches = [i for i, sha in enumerate(main_shas) if tag and sha.startswith(tag)]
    if len(matches) != 1:
        raise ValueError(f"image tag {tag!r} matches {len(matches)} commits on main, not one")
    return matches[0]


def _deliveries(main_shas: list[str], syncs: list[Sync]) -> list[tuple[int, datetime]]:
    """(position on main, when) of each sync, oldest first."""
    ordered = sorted(syncs, key=lambda sync: sync.synced_at)
    return [(_position(main_shas, sync.image_tag), sync.synced_at) for sync in ordered]


def paths(
    main_shas: list[str], changes: list[Change], builds: list[Build], staging: list[Sync], production: list[Sync]
) -> list[Path]:
    """One path per change. `main_shas` is main's history, oldest first.

    A sync delivers every change merged at or before its commit, and each change counts at the first sync that
    reaches it. The first sync in a history only shows what was already deployed, so a change it covers has no known
    date and is left out.
    """
    index = {sha: position for position, sha in enumerate(main_shas)}
    runs = sorted((b.started_at, index[b.revision]) for b in builds if b.revision in index)
    environments = {STAGING: _deliveries(main_shas, staging), PRODUCTION: _deliveries(main_shas, production)}

    result = []
    for change in changes:
        committed = min(change.first_commit_at, change.opened_at)
        entered = {COMMIT: committed, PULL_REQUEST: change.opened_at}
        if change.issue_created_at:
            entered = {WORK_ITEM: min(change.issue_created_at, committed), **entered}

        if change.merged_at and change.merge_sha:
            merged = index[change.merge_sha]
            if any(syncs and syncs[0][0] >= merged for syncs in environments.values()):
                continue
            started = [at for at, position in runs if position >= merged and at >= change.merged_at]
            entered[BUILD] = started[0] if started else change.merged_at
            for stage, syncs in environments.items():
                reached = [at for position, at in syncs if position >= merged]
                if not reached:
                    break
                entered[stage] = max(reached[0], *entered.values())
        result.append(Path(change.number, change.title, entered))
    return result
