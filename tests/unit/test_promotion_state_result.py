"""gitops-promote reports where the tag stands as the promotion-state result (#4038, option a: report only).

Each exit path of both steps writes one state; the steps otherwise behave as before. The step scripts run for real
against local git repos with gh stubbed, using the fixture from test_promote_opens_production_pr.py.
"""

from pathlib import Path

import pytest
import yaml

from tests.unit.test_promote_opens_production_pr import PINNED, PIPELINE, Fixture, _git

STATES = {"superseded", "staging-pending", "staging", "production-pr-open", "production", "no-production-overlay"}


def _pipeline() -> dict:
    return next(d for d in yaml.safe_load_all(PIPELINE.read_text()) if d and d.get("kind") == "Pipeline")


def test_the_task_and_the_pipeline_expose_the_result() -> None:
    spec = _pipeline()["spec"]
    task = next(t for t in spec["tasks"] if t["name"] == "gitops-promote")
    assert [r["name"] for r in task["taskSpec"]["results"]] == ["promotion-state"]
    result = next(r for r in spec["results"] if r["name"] == "promotion-state")
    assert result["value"] == "$(tasks.gitops-promote.results.promotion-state)"


def test_staging_step_not_the_tip_is_superseded(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    fx.tag = "abcdef1"
    assert fx.run("open-promotion-pr").returncode == 0
    assert fx.state("open-promotion-pr") == "superseded"


def test_staging_step_after_the_bump_merges_is_staging(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-promotion-pr").returncode == 0
    assert fx.state("open-promotion-pr") == "staging"


def test_staging_step_with_the_tag_already_there_is_staging(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-promotion-pr").returncode == 0
    fx.state_file("open-promotion-pr").unlink()
    again = fx.run("open-promotion-pr")
    assert again.returncode == 0, again.stderr
    assert "nothing to promote" in again.stdout
    assert fx.state("open-promotion-pr") == "staging"


def test_production_step_not_the_tip_is_superseded(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    fx.tag = "abcdef1"
    assert fx.run("open-production-pr").returncode == 0
    assert fx.state("open-production-pr") == "superseded"


def test_production_step_before_staging_runs_the_tag_is_staging_pending(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-production-pr").returncode == 0
    assert fx.state("open-production-pr") == "staging-pending"


def test_production_step_without_a_prod_overlay(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=None)
    assert fx.run("open-promotion-pr").returncode == 0
    assert fx.run("open-production-pr").returncode == 0
    assert fx.state("open-production-pr") == "no-production-overlay"


def test_production_step_that_opens_the_pr_is_production_pr_open(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-promotion-pr").returncode == 0
    assert fx.run("open-production-pr").returncode == 0
    assert fx.state("open-production-pr") == "production-pr-open"


def test_production_step_with_the_pr_already_open_is_production_pr_open(tmp_path: Path, monkeypatch) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-promotion-pr").returncode == 0
    monkeypatch.setenv("OPEN_PR", "12")
    result = fx.run("open-production-pr")
    assert result.returncode == 0, result.stderr
    assert "already open" in result.stdout
    assert fx.state("open-production-pr") == "production-pr-open"


def test_production_step_once_prod_pins_the_tag_is_production(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    assert fx.run("open-promotion-pr").returncode == 0
    assert fx.run("open-production-pr").returncode == 0
    # An approver merges the production PR.
    gwork = tmp_path / "gitops-work"
    _git(gwork, "fetch", "-q", "origin", f"promote-prod/{fx.tag}")
    _git(gwork, "push", "-q", "origin", "FETCH_HEAD:main")
    again = fx.run("open-production-pr")
    assert again.returncode == 0, again.stderr
    assert "already pins" in again.stdout
    assert fx.state("open-production-pr") == "production"


@pytest.mark.parametrize("step", ["open-promotion-pr", "open-production-pr"])
def test_every_state_written_is_a_known_one(tmp_path: Path, step: str) -> None:
    fx = Fixture(tmp_path, prod_overlay=PINNED)
    fx.run("open-promotion-pr")
    fx.run(step)
    assert fx.state(step) in STATES
