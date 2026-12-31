"""A weekly job fails when a service's Python dependencies resolve differently than when its file was last changed (#1496).

The resolver is faked, so no test touches the network.
"""

import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "python-dependency-check.yml"
_spec = importlib.util.spec_from_file_location("drift", ROOT / "scripts" / "check-dependency-drift.py")
assert _spec is not None and _spec.loader is not None
drift = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(drift)

LOCK = "anyio==4.6.2\nfastapi==0.141.1\nstarlette==0.46.0\n"


class FakeResolver:
    """Answers as of the baseline with `then` and today with `now`; records what it was asked."""

    def __init__(self, then: str, now: str) -> None:
        self.then, self.now = then, now
        self.asked: list[tuple[str, str | None]] = []

    def resolve(self, path: Path, exclude_newer: str | None) -> str:
        self.asked.append((path.name, exclude_newer))
        return self.then if exclude_newer else self.now


@pytest.fixture
def reqs(tmp_path: Path) -> Path:
    path = tmp_path / "requirements.txt"
    path.write_text("fastapi==0.141.1\n")
    return path


def test_pins_are_read_with_normalised_names() -> None:
    text = "# comment\nPyYAML==6.0.1\nzope.interface==7.2\n\n-e ./local\nTyping_Extensions==4.12.2\n"
    assert drift.parse_pins(text) == {"pyyaml": "6.0.1", "zope-interface": "7.2", "typing-extensions": "4.12.2"}


def test_drifted_resolution_fails_with_actionable_output(reqs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    now = "anyio==4.7.0\nfastapi==0.141.1\nsniffio==1.3.1\n"  # anyio moved, sniffio appeared, starlette went
    fake = FakeResolver(LOCK, now)
    assert drift.check([reqs], fake.resolve, lambda _: "2026-11-27T10:00:00Z") == 1
    out = capsys.readouterr().out
    assert "anyio 4.6.2 -> 4.7.0" in out
    assert "sniffio 1.3.1 (new)" in out and "starlette 0.46.0 (gone)" in out
    assert "2026-11-27T10:00:00Z" in out and "==" in out  # says since when, and how to pin it
    assert fake.asked == [("requirements.txt", "2026-11-27T10:00:00Z"), ("requirements.txt", None)]


def test_matching_resolution_passes(reqs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert drift.check([reqs], FakeResolver(LOCK, LOCK).resolve, lambda _: "2026-11-27T10:00:00Z") == 0
    assert "no drift" in capsys.readouterr().out


def test_a_file_that_no_longer_resolves_is_an_error(reqs: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def broken(path: Path, exclude_newer: str | None) -> str:
        raise subprocess.CalledProcessError(1, ["uv"], stderr="No solution found")

    assert drift.check([reqs], broken, lambda _: "2026-11-27T10:00:00Z") == 2
    assert "No solution found" in capsys.readouterr().out


def test_baseline_is_the_last_commit_to_the_file_or_its_includes(tmp_path: Path) -> None:
    who = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com"}
    who |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}

    def git(*args: str, date: str = "") -> None:
        when = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}
        subprocess.run(
            ["git", "-C", str(tmp_path), *args], check=True, capture_output=True, env=os.environ | who | when
        )

    git("init", "-q")
    (tmp_path / "base.txt").write_text("anyio==4.6.2\n")
    (tmp_path / "requirements.txt").write_text("-r base.txt\nfastapi==0.141.1\n")
    git("add", ".")
    git("commit", "-qm", "first", date="2026-11-27T11:00:00+01:00")
    (tmp_path / "base.txt").write_text("anyio==4.6.2\nsniffio==1.3.1\n")
    git("commit", "-qam", "include changed", date="2026-12-02T08:30:00+00:00")
    (tmp_path / "unrelated.txt").write_text("x\n")
    git("add", ".")
    git("commit", "-qm", "unrelated", date="2026-12-20T08:30:00+00:00")
    assert drift.baseline(tmp_path / "requirements.txt") == "2026-12-02T08:30:00Z"


def test_uv_installs_today_in_a_clean_venv_and_compiles_the_baseline(reqs: Path, tmp_path: Path) -> None:
    venv = tmp_path / "venv"
    then = drift.uv_commands(reqs, "/usr/bin/python3.13", venv, "2026-11-27T10:00:00Z")
    assert then == [
        ["uv", "pip", "compile", "--quiet", "--no-header", "--no-annotate", "--python", "/usr/bin/python3.13",
         "--exclude-newer", "2026-11-27T10:00:00Z", str(reqs)],
    ]  # fmt: skip
    now = drift.uv_commands(reqs, "/usr/bin/python3.13", venv, None)
    assert now[0] == ["uv", "venv", "--quiet", "--clear", "--python", "/usr/bin/python3.13", str(venv)]
    assert now[1][:3] == ["uv", "pip", "install"] and str(reqs) in now[1] and "--exclude-newer" not in now[1]
    assert now[2][:3] == ["uv", "pip", "freeze"]


def load() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def test_runs_weekly_and_on_demand() -> None:
    triggers = load().get("on") or load()[True]  # PyYAML reads the bare key `on` as True
    assert set(triggers) == {"schedule", "workflow_dispatch"}
    (cron,) = triggers["schedule"]
    assert cron["cron"].split()[2:4] == ["*", "*"] and cron["cron"].split()[4] != "*"  # once a week
    assert load()["permissions"] == {"contents": "read"}


def test_every_job_logs_start_and_finish_and_has_a_timeout() -> None:
    for name, job in load()["jobs"].items():
        steps = job["steps"]
        assert steps[0]["name"] == "job-start" and "github.sha" in steps[0]["run"], name
        assert steps[-1]["name"] == "job-finish" and steps[-1]["if"] == "always()", name
        assert 0 < job["timeout-minutes"] <= 30, name


def test_actions_are_pinned_by_sha_with_a_version_comment() -> None:
    uses = re.findall(r"^\s*(?:- )?uses:\s*(\S+)(.*)$", WORKFLOW.read_text(), re.MULTILINE)
    assert uses
    for action, comment in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", action), action
        assert re.search(r"#\s*v\d", comment), action


def test_each_service_is_checked_on_its_own_python_and_all_finish() -> None:
    job = load()["jobs"]["drift"]
    assert job["strategy"]["fail-fast"] is False
    assert "services/*/requirements.txt extensions/*/services/*/requirements.txt" in WORKFLOW.read_text()
    setup = next(s for s in job["steps"] if "setup-python" in s.get("uses", ""))
    assert "data-quality" in setup["with"]["python-version"] and "3.11" in setup["with"]["python-version"]
    checkout = next(s for s in job["steps"] if "checkout" in s.get("uses", ""))
    assert checkout["with"]["fetch-depth"] == 0  # the baseline is a file's last commit
    run = next(s for s in job["steps"] if "check-dependency-drift.py" in s.get("run", ""))
    assert run["env"]["FILE"] == "${{ matrix.file }}" and '"$FILE"' in run["run"]
