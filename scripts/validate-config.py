#!/usr/bin/env python3
"""Validate fawkes.config.yaml files against schemas/fawkes-config.v1alpha1.schema.json (#3077, ADR-045).

check-jsonschema (pip install check-jsonschema==0.40.0, the pre-commit hook's version) checks the schema and prints
every error with its field path. The one rule a schema cannot know, that each `services` key names a
platform/apps/<name> directory, is added to the schema here as a list of names. Exit 0 valid, 1 invalid, 2 error.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schemas" / "fawkes-config.v1alpha1.schema.json"


def _schema(apps: list[str], mount: object) -> dict:
    schema = json.loads(SCHEMA.read_text())
    schema["allOf"].append({"properties": {"services": {"propertyNames": {"enum": apps}}}})
    if isinstance(mount, str) and re.fullmatch(r"[A-Za-z0-9_-]+", mount):
        # A path may not start with the file's own mount (3077 question 21): paths are relative to it.
        path = schema["$defs"]["secretPath"]
        path["pattern"] = path["pattern"].replace("^(?!data/)", f"^(?!data/)(?!{mount}/)")
    return schema


def main(configs: list[str]) -> int:
    tool = shutil.which("check-jsonschema")
    if tool is None or not configs:
        print("usage: validate-config.py CONFIG... (needs check-jsonschema on PATH)", file=sys.stderr)
        return 2
    apps = sorted(p.name for p in (ROOT / "platform" / "apps").iterdir() if p.is_dir())
    worst = 0
    with tempfile.TemporaryDirectory() as tmp:
        combined = Path(tmp) / SCHEMA.name
        for config in configs:
            try:
                data = yaml.safe_load(Path(config).read_text()) or {}
            except (OSError, yaml.YAMLError) as err:
                print(f"{config}: {err}", file=sys.stderr)
                return 2
            store = data.get("secretStore") if isinstance(data, dict) else None
            combined.write_text(json.dumps(_schema(apps, store.get("mount") if isinstance(store, dict) else None)))
            worst = max(worst, subprocess.run([tool, "--schemafile", str(combined), config], check=False).returncode)
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
