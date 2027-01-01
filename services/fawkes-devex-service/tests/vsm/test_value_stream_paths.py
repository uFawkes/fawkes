"""How a change moves through the six stages (#3177, docs/ai-sdlc/heads-up-display/spec.md)."""

from datetime import UTC, datetime, timedelta

import pytest
from app.vsm.collector.value_stream import Build, Change, Sync, paths

T0 = datetime(2026, 12, 1, tzinfo=UTC)
MAIN = ["a" * 40, "b" * 40, "c" * 40, "d" * 40]


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


def change(number: int = 1, sha: str | None = "b" * 40, **times: float | None) -> Change:
    hours = {"issue": None, "commit": 2, "opened": 3, "merged": 7, **times}
    return Change(
        number=number,
        title=f"change {number}",
        merge_sha=sha,
        issue_created_at=None if hours["issue"] is None else at(hours["issue"]),
        first_commit_at=at(hours["commit"]),
        opened_at=at(hours["opened"]),
        merged_at=None if hours["merged"] is None else at(hours["merged"]),
    )


# The first sync in a history only says what was already there.
START = Sync("aaaaaaa", at(0))


def test_a_shipped_change_passes_every_stage() -> None:
    [path] = paths(
        MAIN,
        [change(issue=0)],
        [Build("b" * 40, at(7.1))],
        staging=[START, Sync("bbbbbbb", at(8))],
        production=[START, Sync("bbbbbbb", at(10))],
    )
    assert path.entered == {
        "Work item": at(0),
        "Commit": at(2),
        "Pull request": at(3),
        "Build": at(7.1),
        "Deploy to staging": at(8),
        "Promotion to production": at(10),
    }


def test_without_an_issue_the_path_starts_at_the_first_commit() -> None:
    [path] = paths(MAIN, [change()], [], [START], [START])
    assert list(path.entered) == ["Commit", "Pull request", "Build"]


def test_an_open_pull_request_is_work_in_progress() -> None:
    [path] = paths(MAIN, [change(sha=None, merged=None)], [], [START], [START])
    assert list(path.entered) == ["Commit", "Pull request"]


def test_a_sync_delivers_every_change_merged_before_its_commit() -> None:
    both = [change(1, "b" * 40), change(2, "c" * 40)]
    shipped = paths(MAIN, both, [], [START, Sync("ccccccc", at(8))], [START, Sync("ccccccc", at(9))])
    assert [p.entered["Promotion to production"] for p in shipped] == [at(9), at(9)]


def test_a_rollback_and_a_second_deploy_do_not_move_the_date() -> None:
    syncs = [START, Sync("bbbbbbb", at(8)), Sync("aaaaaaa", at(9)), Sync("bbbbbbb", at(10))]
    [path] = paths(MAIN, [change()], [], syncs, [START])
    assert path.entered["Deploy to staging"] == at(8)


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_a_change_delivered_before_the_history_starts_is_left_out(environment: str) -> None:
    histories = {"staging": [START], "production": [START], environment: [Sync("bbbbbbb", at(8))]}
    assert paths(MAIN, [change()], [], **histories) == []


def test_build_falls_back_to_the_merge_when_its_run_was_pruned() -> None:
    [path] = paths(MAIN, [change()], [], [START], [START])
    assert path.entered["Build"] == at(7)


def test_build_ignores_runs_of_older_commits_and_later_reruns() -> None:
    runs = [Build("a" * 40, at(7.5)), Build("b" * 40, at(20)), Build("b" * 40, at(7.2)), Build("f" * 40, at(7.1))]
    [path] = paths(MAIN, [change()], runs, [START], [START])
    assert path.entered["Build"] == at(7.2)


def test_dates_never_run_backwards() -> None:
    # An issue opened after the work began, and a first commit rewritten after the pull request was opened.
    [path] = paths(MAIN, [change(issue=5, commit=4, opened=3)], [], [START], [START])
    assert list(path.entered.values()) == sorted(path.entered.values())
    assert path.entered["Work item"] == at(3)


@pytest.mark.parametrize("tag", ["fffffff", ""])
def test_a_deployed_tag_that_is_not_one_commit_on_main_is_an_error(tag: str) -> None:
    with pytest.raises(ValueError, match="image tag"):
        paths(MAIN, [change()], [], [START, Sync(tag, at(8))], [START])


def test_an_environment_never_synced_delivers_nothing() -> None:
    [path] = paths(MAIN, [change()], [], [], [])
    assert list(path.entered)[-1] == "Build"
