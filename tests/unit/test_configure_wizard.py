"""The guided command writes a fawkes.config.yaml that passes the validator (#3080, ADR-045).

Answers come from an --answers file or from stdin, one per prompt. The same answers give the same bytes, and a
second run changes nothing. No secret value is asked for or written: the file holds OpenBao paths only, and the
command names each path the owner supplies with scripts/put-secret.sh. It validates with check-jsonschema before
writing; without it these tests skip. Plan: docs/ai-sdlc/deployment-config-wizard/plan.md.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "configure.py"
VALIDATOR = ROOT / "scripts" / "validate-config.py"

pytestmark = pytest.mark.skipif(shutil.which("check-jsonschema") is None, reason="check-jsonschema not installed")

# An adopter on Azure and GitHub with SonarCloud as SaaS and no Mattermost; in prompt order for the stdin run.
ANSWERS = {
    "name": "acme-dev",
    "environment": "dev",
    "domain": "platform.acme.example",
    "tlsIssuer": "letsencrypt-prod",
    "cloud": "azure",
    "region": "northeurope",
    "gitHost": "github",
    "gitOrg": "acme",
    "registryHost": "ghcr.io",
    "registryOrg": "acme",
    "services": "sonarqube=saas, mattermost=disabled, grafana=self-hosted",
    "sonarqube.endpoint": "https://sonarcloud.io",
    "sonarqube.secretRef": "fawkes/sonarqube-scan-token",
}


def _run(tmp_path: Path, answers: dict[str, str] | None, *extra: str) -> subprocess.CompletedProcess[str]:
    args = [sys.executable, str(SCRIPT), "--output", str(tmp_path / "fawkes.config.yaml"), *extra]
    stdin = None
    if answers is None:
        stdin = "\n".join(ANSWERS.values()) + "\n"
    else:
        (tmp_path / "answers.yaml").write_text(yaml.safe_dump(answers))
        args += ["--answers", str(tmp_path / "answers.yaml")]
    return subprocess.run(args, input=stdin, capture_output=True, text=True, check=False)


def test_scripted_answers_write_a_config_the_validator_passes(tmp_path: Path) -> None:
    result = _run(tmp_path, ANSWERS)
    assert result.returncode == 0, result.stderr
    out = tmp_path / "fawkes.config.yaml"
    check = subprocess.run([sys.executable, str(VALIDATOR), str(out)], capture_output=True, text=True, check=False)
    assert check.returncode == 0, check.stdout + check.stderr
    config = yaml.safe_load(out.read_text())
    assert config["domain"]["base"] == "platform.acme.example"
    assert config["cloud"] == {"provider": "azure", "region": "northeurope"}
    assert config["services"]["sonarqube"]["mode"] == "saas"
    assert config["services"]["mattermost"] == {"mode": "disabled"}
    assert "render-config.py" in result.stdout, "prints the next step"


def test_stdin_answers_write_the_same_file(tmp_path: Path) -> None:
    from_file = tmp_path / "file"
    from_stdin = tmp_path / "stdin"
    from_file.mkdir()
    from_stdin.mkdir()
    assert _run(from_file, ANSWERS).returncode == 0
    result = _run(from_stdin, None)
    assert result.returncode == 0, result.stderr
    assert (from_stdin / "fawkes.config.yaml").read_text() == (from_file / "fawkes.config.yaml").read_text()


def test_rerun_with_the_same_answers_changes_nothing(tmp_path: Path) -> None:
    assert _run(tmp_path, ANSWERS).returncode == 0
    out = tmp_path / "fawkes.config.yaml"
    before = (out.read_bytes(), out.stat().st_mtime_ns)
    again = _run(tmp_path, ANSWERS)
    assert again.returncode == 0, again.stderr
    assert "unchanged" in again.stdout
    assert (out.read_bytes(), out.stat().st_mtime_ns) == before


def test_other_answers_do_not_replace_a_file_without_force(tmp_path: Path) -> None:
    assert _run(tmp_path, ANSWERS).returncode == 0
    out = tmp_path / "fawkes.config.yaml"
    before = out.read_text()
    other = {**ANSWERS, "domain": "platform.other.example"}
    refused = _run(tmp_path, other)
    assert refused.returncode == 1
    assert out.read_text() == before
    assert _run(tmp_path, other, "--force").returncode == 0
    assert "platform.other.example" in out.read_text()


def test_an_invalid_answer_writes_nothing(tmp_path: Path) -> None:
    result = _run(tmp_path, {**ANSWERS, "domain": "Not A Domain"})
    assert result.returncode == 1
    assert "domain.base" in result.stdout + result.stderr
    assert not (tmp_path / "fawkes.config.yaml").exists()


def test_no_secret_is_asked_for_or_written(tmp_path: Path) -> None:
    # An answer that is not a question is refused, so a value cannot be slipped into the file.
    planted = _run(tmp_path, {**ANSWERS, "githubToken": "ghp_not-a-real-token"})
    assert planted.returncode == 2
    assert "ghp_not-a-real-token" not in planted.stdout + planted.stderr
    assert not (tmp_path / "fawkes.config.yaml").exists()

    result = _run(tmp_path, None)
    assert result.returncode == 0, result.stderr
    assert "password" not in result.stdout.lower()
    config = yaml.safe_load((tmp_path / "fawkes.config.yaml").read_text())
    paths = [*config["gitHost"]["secretRefs"].values(), *config["services"]["sonarqube"]["secretRefs"]]
    assert paths == ["fawkes/tekton-gitops-github-token", "fawkes/github-webhook-secret", "fawkes/sonarqube-scan-token"]
    # The owner is told how to supply each one the scripts do not generate, the value read from stdin.
    assert "put-secret.sh fawkes tekton-gitops-github-token token=-" in result.stdout
    assert "put-secret.sh fawkes sonarqube-scan-token" in result.stdout
    assert "put-secret.sh fawkes github-webhook-secret" not in result.stdout, "store-secrets.sh generates it"
