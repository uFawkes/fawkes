#!/usr/bin/env bash
# scripts/scaffold-smoke.sh — prove a new Python service passes the pipeline's own lint and tests (#2602).
#
# Renders templates/python-service/skeleton with the form's values into a temporary folder, then runs the
# commands of the lint-and-test task in platform/apps/tekton/golden-path-pipeline.yaml there, in a fresh
# virtualenv as the task runs in a fresh python image. It creates no repository and pushes nothing.
# tests/unit/test_scaffold_smoke.py fails if lint() or unit_tests() below differ from the task's steps.
#
# Usage: scripts/scaffold-smoke.sh [--skeleton DIR] [--no-venv] [--keep]
#   --skeleton DIR  render DIR instead of the template's skeleton
#   --no-venv       use the tools already on PATH instead of a fresh virtualenv
#   --keep          keep the rendered folder and print where it is
# Exit: 0 lint and tests pass, 2 the skeleton could not be rendered, otherwise the failing command's code.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKELETON="$ROOT/templates/python-service/skeleton"
VENV=true
KEEP=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skeleton)
      SKELETON="$2"
      shift 2
      ;;
    --no-venv)
      VENV=false
      shift
      ;;
    --keep)
      KEEP=true
      shift
      ;;
    *)
      echo "usage: $0 [--skeleton DIR] [--no-venv] [--keep]" >&2
      exit 64
      ;;
  esac
done

# The form's values: port has a default (templates/defaults/parameters/deployment-config.yaml); name,
# description and owner are required, so these stand in, with a name the repoUrl pattern accepts.
export SMOKE_NAME="scaffold-smoke-fawkes-path"
export SMOKE_DESCRIPTION="Scaffold smoke test service"
export SMOKE_OWNER="group:default/platform-team"
export SMOKE_PORT="8000"

# The lint step of lint-and-test, command for command.
lint() {
  pip install --no-cache-dir --quiet ruff==0.17.7
  ruff check .
  ruff format --check .
}

# The test step of lint-and-test, command for command.
unit_tests() {
  pip install --no-cache-dir --quiet \
    -r requirements.txt -r requirements-dev.txt pytest-cov
  pytest tests/unit -q --cov=app --cov-report=xml:coverage.xml
}

WORK="$(mktemp -d)"
if [[ "$KEEP" == true ]]; then
  trap 'echo "rendered service kept in $WORK/svc"' EXIT
else
  trap 'rm -rf "$WORK"' EXIT
fi

# fetch:template's values: ${{ values.x }}, ${{ values.x | default('v') }} and
# ${{ (values.repoUrl | parseRepoUrl).owner|repo }}. Anything else stops the render.
python3 - "$SKELETON" "$WORK/svc" << 'PY' || exit 2
import os, re, shutil, sys
from pathlib import Path

src, dest = Path(sys.argv[1]), Path(sys.argv[2])
values = {k: os.environ[f"SMOKE_{k.upper()}"] for k in ("name", "description", "owner", "port")}
values["repoUrl"] = f"github.com?owner=uFawkes&repo={values['name']}"
pattern = re.compile(r"\$\{\{\s*values\.(\w+)\s*(?:\|\s*default\('([^']*)'\)\s*)?\}\}")
repo_part = re.compile(r"\$\{\{\s*\(\s*values\.repoUrl\s*\|\s*parseRepoUrl\s*\)\.(owner|repo)\s*\}\}")
repo_url = {"owner": "uFawkes", "repo": values["name"]}
shutil.copytree(src, dest)
unknown = set()
for path in dest.rglob("*"):
    if not path.is_file():
        continue
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue
    def fill(m):
        if m.group(1) in values:
            return values[m.group(1)]
        if m.group(2) is not None:
            return m.group(2)
        unknown.add(f"{path.relative_to(dest)}: {m.group(0)}")
        return m.group(0)
    rendered = repo_part.sub(lambda m: repo_url[m.group(1)], pattern.sub(fill, text))
    if "${{" in rendered or "{%" in rendered:
        unknown.update(f"{path.relative_to(dest)}: {s}" for s in re.findall(r"\$\{\{[^}]*\}\}|\{%[^%]*%\}", rendered))
    path.write_text(rendered)
if unknown:
    print("scaffold-smoke: cannot render " + "; ".join(sorted(unknown)), file=sys.stderr)
    sys.exit(2)
PY

cd "$WORK/svc"
if [[ "$VENV" == true ]]; then
  python3 -m venv "$WORK/venv"
  # shellcheck disable=SC1091
  source "$WORK/venv/bin/activate"
fi
echo "scaffold-smoke: rendered $SKELETON as $SMOKE_NAME with $(python3 --version)"

# Each step stops at its first failing command, as the task's `set -eu` does.
set -E
step=""
trap 'echo "scaffold-smoke: $step failed (the pipeline'"'"'s $step step would fail too)" >&2' ERR
step="lint"
lint
echo "scaffold-smoke: lint passed"
step="test"
unit_tests
echo "scaffold-smoke: lint and unit tests passed"
