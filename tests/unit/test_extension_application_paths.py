"""An extension's Argo CD Application must point at a directory that exists."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
APPLICATIONS = sorted((ROOT / "extensions").glob("*/*-application.yaml"))


@pytest.mark.unit
@pytest.mark.parametrize("application", APPLICATIONS, ids=lambda p: p.name)
def test_application_source_path_exists(application: Path) -> None:
    for document in yaml.safe_load_all(application.read_text()):
        source = (document or {}).get("spec", {}).get("source", {})
        if "path" in source:
            assert (ROOT / source["path"]).is_dir(), source["path"]
