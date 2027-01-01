"""Templates run the shared pipeline, not a copy that never runs and merges with --admin (#4048)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name", ["python-service", "java-service", "nodejs-service"])
def test_the_template_has_no_pipeline_copy_and_no_admin_merge(name: str) -> None:
    assert not (ROOT / "templates" / name / "skeleton" / "tekton-pipeline.yaml").exists()
    files = [p for p in (ROOT / "templates" / name).rglob("*") if p.is_file()]
    assert files and [p for p in files if "--admin" in p.read_text(errors="ignore")] == []


def test_no_template_has_a_pipeline_copy_or_merges_with_admin() -> None:
    assert not list((ROOT / "templates").glob("*/skeleton/tekton-pipeline.yaml"))
    files = [p for p in (ROOT / "templates").rglob("*") if p.is_file()]
    assert [p for p in files if "--admin" in p.read_text(errors="ignore")] == []
