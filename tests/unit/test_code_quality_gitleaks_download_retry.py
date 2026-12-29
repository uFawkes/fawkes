"""The gitleaks install in code-quality.yml retries a bad download (#3889).

A transient bad download on main (run 52361701389) failed the checksum, and while it was the
latest result, other PRs' merge gates went red. The step now retries the download and checksum,
and still fails when every attempt is bad.
"""

import hashlib
import io
import os
import subprocess
import tarfile
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/code-quality.yml"
STEP = "Install gitleaks (pinned, checksum verified)"


def _step() -> dict:
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    return next(s for s in jobs["python-lint-and-test"]["steps"] if s["name"] == STEP)


def _archive() -> bytes:
    script = b"#!/bin/sh\necho 8.30.1\n"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo("gitleaks")
        info.size = len(script)
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(script))
    return buf.getvalue()


def _run(tmp_path: Path, bad_downloads: int) -> subprocess.CompletedProcess:
    good = tmp_path / "good.tar.gz"
    good.write_bytes(_archive())
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    counter = tmp_path / "count"
    counter.write_text("0")
    # A fake curl: the first `bad_downloads` calls write a corrupt file, later ones the good one.
    (fakes / "curl").write_text(
        "#!/bin/sh\n"
        'out=""; while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out="$2"; shift; done\n'
        f'n=$(( $(cat "{counter}") + 1 )); echo "$n" > "{counter}"\n'
        f'if [ "$n" -le {bad_downloads} ]; then echo corrupt > "$out"; else cp "{good}" "$out"; fi\n'
    )
    (fakes / "sleep").write_text("#!/bin/sh\nexit 0\n")
    for f in fakes.iterdir():
        f.chmod(0o755)
    runner_temp = tmp_path / "runner"
    runner_temp.mkdir()
    step = _step()
    env = {
        **os.environ,
        **step["env"],
        "GITLEAKS_SHA256": hashlib.sha256(good.read_bytes()).hexdigest(),
        "PATH": f"{fakes}:{os.environ['PATH']}",
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_PATH": str(tmp_path / "github_path"),
    }
    return subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True, text=True, check=False)


def test_one_bad_download_is_retried(tmp_path: Path) -> None:
    result = _run(tmp_path, bad_downloads=1)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "8.30.1" in result.stdout


def test_every_download_bad_still_fails(tmp_path: Path) -> None:
    result = _run(tmp_path, bad_downloads=99)
    assert result.returncode != 0
    assert not (tmp_path / "runner/bin/gitleaks").exists()


def test_checksum_check_is_kept() -> None:
    assert "sha256sum --check --strict" in _step()["run"]
