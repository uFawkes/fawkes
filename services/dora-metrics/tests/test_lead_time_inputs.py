"""Reading lead_times()'s inputs from GitHub (#3892): main's history and the merged pull requests.

The responses are trimmed from uFawkes/python-fawkes-path, recorded on 2026-12-29.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from app.collectors.github import GitHubCollector
from app.lead_time import Change

REPO = "uFawkes/python-fawkes-path"
NEWEST = "509f0157627819212447dded28d979d2248ed6e8"
OLDER = "95e798dbf69cd2246dc2487d5708844699f58b4a"

LISTING = [{"mergeCommit": {"oid": NEWEST}, "number": 20}]
COMMITS = {
    "commits": [
        {
            "authoredDate": "2026-12-26T21:12:36Z",
            "committedDate": "2026-12-26T21:13:00Z",
            "oid": "dec47e17d63f34d6e4766dc5253e25666665a7fd",
        },
        {
            "authoredDate": "2026-12-26T20:00:00Z",
            "committedDate": "2026-12-26T21:14:00Z",
            "oid": "0000000000000000000000000000000000000001",
        },
    ]
}


def _fake_gh(listing: list[dict] = LISTING, commits: dict = COMMITS, fail: str = ""):
    def run(argv, **_kwargs):
        command = " ".join(argv[1:])
        if fail and fail in command:
            raise subprocess.CalledProcessError(1, argv, stderr="HTTP 502: Bad Gateway")
        if "/commits?" in command:
            stdout = f"{NEWEST}\n{OLDER}\n"  # GitHub lists newest first
        elif argv[1] == "api":
            stdout = f"{REPO}\n"
        elif argv[1:3] == ["pr", "list"]:
            stdout = json.dumps(listing)
        else:
            stdout = json.dumps(commits)
        return type("Result", (), {"stdout": stdout})()

    return run


def _read(run) -> tuple[list[str], list[Change]]:
    with patch("app.collectors.github.subprocess.run", side_effect=run):
        return GitHubCollector().read_lead_time_inputs(REPO)


def test_main_history_is_oldest_first() -> None:
    assert _read(_fake_gh())[0] == [OLDER, NEWEST]


def test_a_change_starts_when_its_first_commit_was_authored() -> None:
    # Authored, not committed: a rebase rewrites the committed date and would hide the time spent in review.
    assert _read(_fake_gh())[1] == [
        Change(pr="20", merge_sha=NEWEST, first_commit_at=datetime(2026, 12, 26, 20, 0, tzinfo=UTC))
    ]


@pytest.mark.parametrize("failing", ["/commits?", "pr list", "pr view"])
def test_an_api_error_is_raised_with_context(failing: str) -> None:
    with pytest.raises(RuntimeError, match=rf"{REPO}.*HTTP 502"):
        _read(_fake_gh(fail=failing))


def test_a_pull_request_without_commits_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="pull request 20"):
        _read(_fake_gh(commits={"commits": []}))


def test_a_merged_pull_request_without_a_merge_commit_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="pull request 20"):
        _read(_fake_gh(listing=[{"mergeCommit": None, "number": 20}]))


def test_a_truncated_pull_request_list_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="limit"):
        _read(_fake_gh(listing=LISTING * 500))


def test_a_merge_commit_missing_from_main_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="not on main"):
        _read(_fake_gh(listing=[{"mergeCommit": {"oid": "f" * 40}, "number": 20}]))
