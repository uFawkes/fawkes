#!/usr/bin/env python3
"""Fail when a requirements file resolves differently today than when it was last changed (#1496, ADR-034).

`==` pins fix direct dependencies only. No lock file is committed, so the expected resolution is the file's own at
its last (reviewed) commit: `uv pip compile --exclude-newer <that date>`. Today's is a real install into a clean
venv, then `uv pip freeze`. Any difference is drift.

Usage: check-dependency-drift.py REQUIREMENTS... [--python PATH]
Exit 0: no drift. 1: drift. 2: a file did not resolve or install.
"""

import argparse
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

Resolver = Callable[[Path, str | None], str]


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()  # PEP 503


def parse_pins(text: str) -> dict[str, str]:
    """`name==version` lines of a freeze or compile output; options, comments and URLs are skipped."""
    pins = {}
    for line in text.splitlines():
        match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^]]*\])?\s*==\s*([^\s;#]+)", line)
        if match:
            pins[normalise(match[1])] = match[2]
    return pins


def includes(path: Path) -> list[Path]:
    """The file and every file it pulls in with -r, so a change to either moves the baseline."""
    found = [path]
    for line in path.read_text().splitlines():
        match = re.match(r"\s*(?:-r|--requirement)[\s=]+(\S+)", line)
        if match:
            found += includes(path.parent / match[1])
    return found


def baseline(path: Path) -> str:
    """The committer date, in UTC, of the last commit that touched the file or one it includes."""
    files = [str(p.resolve()) for p in includes(path)]
    cmd = ["git", "-C", str(path.parent), "log", "-1", "--format=%cI", "--", *files]
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()
    if not out:
        raise ValueError(f"{path} has no commit, so there is no reviewed resolution to compare with")
    return datetime.fromisoformat(out).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def uv_commands(path: Path, python: str, venv: Path, exclude_newer: str | None) -> list[list[str]]:
    """As of a date: resolve only. Today: install into a clean venv and freeze it."""
    if exclude_newer:
        compile_ = ["uv", "pip", "compile", "--quiet", "--no-header", "--no-annotate", "--python", python]
        return [[*compile_, "--exclude-newer", exclude_newer, str(path)]]
    target = ["--python", str(venv / "bin" / "python")]
    return [
        ["uv", "venv", "--quiet", "--clear", "--python", python, str(venv)],
        ["uv", "pip", "install", "--quiet", *target, "-r", str(path)],
        ["uv", "pip", "freeze", *target],
    ]


def uv_resolver(python: str) -> Resolver:
    def resolve(path: Path, exclude_newer: str | None) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            out = ""
            for cmd in uv_commands(path, python, Path(tmp) / "venv", exclude_newer):
                out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
            return out

    return resolve


def differences(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    found = []
    for name in sorted(expected.keys() | actual.keys()):
        then, now = expected.get(name), actual.get(name)
        if then and now and then != now:
            found.append(f"{name} {then} -> {now}")
        elif now and not then:
            found.append(f"{name} {now} (new)")
        elif then and not now:
            found.append(f"{name} {then} (gone)")
    return found


def check(files: Iterable[Path], resolve: Resolver, since: Callable[[Path], str]) -> int:
    status = 0
    for path in files:
        try:
            when = since(path)
            expected = parse_pins(resolve(path, when))
            actual = parse_pins(resolve(path, None))
        except (subprocess.CalledProcessError, OSError, ValueError) as exc:
            detail = (getattr(exc, "stderr", None) or str(exc)).strip().replace("\n", "%0A")  # one annotation
            print(f"::error file={path}::{path} could not be resolved or installed: {detail}")
            status = 2
            continue
        drift = differences(expected, actual)
        if not drift:
            print(f"{path}: no drift since {when} ({len(actual)} packages)")
            continue
        print(
            f"::error file={path}::{path} installs differently than at its last change ({when}): "
            f"{'; '.join(drift)}. Pin each moved package with == in this file (ADR-034), "
            "or bump it on purpose in a reviewed change."
        )
        status = max(status, 1)
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--python", default=sys.executable, help="interpreter to resolve for (default: this one)")
    args = parser.parse_args(argv)
    return check(args.files, uv_resolver(args.python), baseline)


if __name__ == "__main__":
    sys.exit(main())
