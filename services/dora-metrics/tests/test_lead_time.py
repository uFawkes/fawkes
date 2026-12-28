"""Lead time for a golden-path service: from a pull request's first commit to its production sync (#3671).

docs/ai-sdlc/dora-lead-time/plan.md, batch 2. The owner's answers: start at the pull request's first commit (L1),
python-fawkes-path first (L2). Promotions here are made up; reading them from GitHub and Argo CD comes next.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.lead_time import Change, ProdSync, lead_times

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
# main's history of the service repo, oldest first; each PR merges as one commit.
MAIN = ["aaaaaaa1111", "bbbbbbb2222", "ccccccc3333", "ddddddd4444"]


def change(pr: str, merge_sha: str, hours_before: float) -> Change:
    return Change(pr=pr, merge_sha=merge_sha, first_commit_at=T0 - timedelta(hours=hours_before))


def sync(tag: str, hours_after: float) -> ProdSync:
    return ProdSync(image_tag=tag, synced_at=T0 + timedelta(hours=hours_after))


def test_a_normal_change_runs_from_its_first_commit_to_the_production_sync() -> None:
    result = lead_times(MAIN, [change("1", "aaaaaaa1111", 10)], [sync("aaaaaaa", 2)])

    assert result.lead_times == {"1": timedelta(hours=12)}
    assert result.waiting == []


def test_a_change_never_promoted_is_waiting_not_zero() -> None:
    changes = [change("1", "aaaaaaa1111", 10), change("2", "bbbbbbb2222", 5)]

    result = lead_times(MAIN, changes, [sync("aaaaaaa", 2)])

    assert result.lead_times == {"1": timedelta(hours=12)}
    assert result.waiting == ["2"]


def test_a_rollback_adds_no_lead_time_and_a_later_redeploy_does_not_count_twice() -> None:
    changes = [change("1", "aaaaaaa1111", 10), change("2", "bbbbbbb2222", 5)]
    syncs = [sync("bbbbbbb", 2), sync("aaaaaaa", 3), sync("bbbbbbb", 6)]

    result = lead_times(MAIN, changes, syncs)

    # Both reached production in the first sync; the rollback and the redeploy change nothing.
    assert result.lead_times == {"1": timedelta(hours=12), "2": timedelta(hours=7)}
    assert result.waiting == []


def test_two_changes_promoted_together_each_count_from_their_own_first_commit() -> None:
    changes = [change("1", "aaaaaaa1111", 10), change("2", "bbbbbbb2222", 5), change("3", "ccccccc3333", 1)]

    result = lead_times(MAIN, changes, [sync("ccccccc", 2)])

    assert result.lead_times == {
        "1": timedelta(hours=12),
        "2": timedelta(hours=7),
        "3": timedelta(hours=3),
    }


def test_syncs_are_taken_in_time_order_whatever_order_they_arrive_in() -> None:
    changes = [change("1", "aaaaaaa1111", 10), change("2", "bbbbbbb2222", 5)]

    result = lead_times(MAIN, changes, [sync("bbbbbbb", 6), sync("aaaaaaa", 2)])

    assert result.lead_times == {"1": timedelta(hours=12), "2": timedelta(hours=11)}


def test_a_tag_that_is_not_on_main_is_an_error_not_a_skipped_promotion() -> None:
    with pytest.raises(ValueError, match="eeeeeee"):
        lead_times(MAIN, [change("1", "aaaaaaa1111", 10)], [sync("eeeeeee", 2)])
