"""The PR size gate counts only the PR's own lines, even when main has moved on.

On pull_request runs, actions/checkout checks out the merge of the PR into the
current main. The first parent of that merge commit is that main tip. The
event's base.sha can be older, so diffing from it also counts whatever merged
to main since. Owner's choice, 31 Dec 2026 (PR Size Gate question 1, option 1).
"""

import pathlib
import subprocess

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci-pr-size.yml"
CHECK = ROOT / "scripts" / "check-pr-size.sh"


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _size_step():
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["pr-size-check"]["steps"]
    return next(s for s in steps if s.get("name") == "Check PR size")


def test_the_gate_diffs_from_the_merge_commits_first_parent():
    run = _size_step()["run"]
    assert "scripts/check-pr-size.sh HEAD^1 HEAD" in run
    assert "base.sha" not in str(_size_step())


def test_the_first_parent_ignores_what_merged_to_main_after_the_pr_opened(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    _git(repo, "switch", "-qc", "pr")
    (repo / "pr.txt").write_text("".join(f"{i}\n" for i in range(50)))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "pr")
    _git(repo, "switch", "-q", "main")
    (repo / "other.txt").write_text("".join(f"{i}\n" for i in range(500)))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "other work merged to main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge ref", "pr")

    out = subprocess.run(["bash", str(CHECK), "HEAD^1", "HEAD"], cwd=repo, capture_output=True, text=True, check=False)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "50 lines changed" in out.stdout

    # The stale base the gate used before: the PR's original fork point.
    stale = subprocess.run(
        ["bash", str(CHECK), "HEAD^2^", "HEAD"], cwd=repo, capture_output=True, text=True, check=False
    )
    assert stale.returncode == 1
    assert "550 lines changed" in stale.stdout
