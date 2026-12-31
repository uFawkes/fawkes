"""/argocd-diff passes --namespace on to the argocd CLI instead of misreading it (#3939)."""

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMMAND = (ROOT / ".agents/commands/argocd-diff.md").read_text()
_BLOCK = re.search(r"## Implementation.*?```bash\n(.*?)```", COMMAND, re.DOTALL)
if _BLOCK is None:
    raise ValueError("argocd-diff.md has no bash block under ## Implementation")
SCRIPT = _BLOCK.group(1)


def run(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run the command's script with a fake argocd that records its arguments."""
    log = tmp_path / "argocd.args"
    fake = tmp_path / "argocd"
    fake.write_text(f'#!/bin/bash\nprintf "%s\\n" "$*" >> "{log}"\n')
    fake.chmod(0o755)
    script = tmp_path / "argocd-diff.sh"
    script.write_text(SCRIPT)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    result = subprocess.run(["bash", str(script), *args], check=False, capture_output=True, text=True, env=env)
    return result, log.read_text() if log.exists() else ""


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (("my-app",), "app diff my-app --app-namespace argocd --grpc-web"),
        (("my-app", "--namespace", "team-a"), "app diff my-app --app-namespace team-a --grpc-web"),
        (("--namespace", "team-a", "my-app"), "app diff my-app --app-namespace team-a --grpc-web"),
        (("my-app", "--grpc-web"), "app diff my-app --app-namespace argocd --grpc-web"),
    ],
)
def test_namespace_reaches_argocd(tmp_path, args, expected):
    result, called = run(tmp_path, *args)
    assert result.returncode == 0, result.stderr
    assert called.strip() == expected


@pytest.mark.parametrize("args", [(), ("--namespace",), ("my-app", "--bogus"), ("a", "b")])
def test_bad_arguments_print_usage_and_call_nothing(tmp_path, args):
    result, called = run(tmp_path, *args)
    assert result.returncode != 0
    assert "Usage:" in result.stderr
    assert called == ""
