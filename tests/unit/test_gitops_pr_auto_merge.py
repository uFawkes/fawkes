"""The Update GitOps job queues auto-merge instead of a merge loop that always fails (#3149, option 1).

main-protection requires four status checks that only report after the bump PR opens, so the job's
five immediate `gh pr merge` attempts were always refused and every service build ended red. The job
now opens the PR and runs `gh pr merge --auto --squash`; GitHub merges once the rules are met.

The bump branch starts from main as it is when the job runs, not from the commit that started the
build (#3668). When a workflow file changed on main during the build, a branch cut from the older
commit carried the older workflow, and GitHub refused the push: "refusing to allow a GitHub App to
create or update workflow ... without `workflows` permission".
"""

from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/reusable-python-service-golden-path.yml"


def _steps() -> list:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["update-gitops"]["steps"]


def _step() -> dict:
    return next(s for s in _steps() if "gh pr create" in s.get("run", ""))


def test_the_job_queues_auto_merge_once():
    run = _step()["run"]
    assert 'gh pr merge "${BRANCH}" --auto --squash' in run
    assert run.count("gh pr merge") == 1


def test_no_retry_loop_or_failure_after_the_pr_opens():
    run = _step()["run"]
    assert "for attempt" not in run
    assert "Failed to merge GitOps PR" not in run


def test_the_comment_no_longer_claims_zero_required_reviews():
    assert "so the bot can merge it immediately" not in _step()["run"]


def test_the_bump_branch_starts_from_the_current_main():
    checkout = next(s for s in _steps() if s.get("uses", "").startswith("actions/checkout@"))
    assert checkout.get("with", {}).get("ref") == "main"


def test_the_bump_branch_is_cut_from_the_checked_out_main():
    run = _step()["run"]
    assert 'git checkout -b "${BRANCH}"' in run
    assert "GITHUB_SHA}" not in run.split('git checkout -b "${BRANCH}"')[0]


def test_a_newer_bump_closes_the_older_ones_for_the_same_service():
    """Merging an older bump after a newer one would put an older image back (#3913)."""
    run = _step()["run"]
    after_create = run.split("gh pr create", 1)[1]
    assert "gh pr list --state open --base main" in after_create
    assert '"^gitops/" + env.SERVICE_NAME + "-[0-9a-f]+$"' in after_create  # only this service's bump branches
    assert "export BRANCH" in after_create and ".headRefName != env.BRANCH" in after_create  # not the one just opened
    assert 'gh pr close "${old}"' in after_create
    assert "--delete-branch" not in run  # deleting branches stays the owner's call
