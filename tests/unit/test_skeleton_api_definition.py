"""Every file a skeleton's catalog-info.yaml reads must be in the skeleton.

The python-service one read ./openapi.yaml, which did not exist, so catalog:register failed with 400.
"""

import re
from pathlib import Path

import pytest
import yaml

TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
NAMES = ["python-service", "nodejs-service", "java-service"]


@pytest.mark.parametrize("name", NAMES)
def test_catalog_info_references_only_files_the_skeleton_has(name: str) -> None:
    skeleton = TEMPLATES / name / "skeleton"
    for ref in re.findall(r"\$text:\s*(\./\S+)", (skeleton / "catalog-info.yaml").read_text()):
        assert (skeleton / ref).is_file(), f"{name}: {ref} is missing"


def test_python_openapi_documents_only_routes_the_app_has() -> None:
    skeleton = TEMPLATES / "python-service" / "skeleton"
    definition = yaml.safe_load((skeleton / "openapi.yaml").read_text())
    routes = set(re.findall(r'@app\.get\("([^"]+)"\)', (skeleton / "app/main.py").read_text()))
    assert definition["openapi"].startswith("3.")
    assert {"/health", "/ready"} <= set(definition["paths"]) <= routes
