#!/usr/bin/env python3
"""Ask a deployment's choices and write its fawkes.config.yaml (#3080, ADR-045).

Asks the Git host, cloud, domain and SaaS-or-self-hosted per service, one prompt per line on stdin, or reads the
same answers from a YAML file (--answers, keys as in ANSWER_KEYS below plus <service>.endpoint and
<service>.secretRef for each SaaS service). It never asks for a secret value: the file holds OpenBao paths only,
and the command names each one the owner puts in with scripts/put-secret.sh. The file is checked with
scripts/validate-config.py before it is written, so an invalid one is never written. The same answers write the
same bytes: a second run reports "unchanged" and leaves the file alone, and other answers replace an existing
file only with --force. It does not deploy or touch a cluster.

Usage: configure.py [--answers FILE] [--output PATH] [--force]
Exit 0 written or unchanged, 1 invalid answers or file kept, 2 usage error.
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
ANSWER_KEYS = ("name", "environment", "domain", "tlsIssuer", "cloud", "region", "gitHost", "gitOrg")
ANSWER_KEYS += ("registryHost", "registryOrg", "services")
# The paths the platform's ExternalSecrets read for the Git host (platform/apps/openbao-secrets/externalsecrets.yaml).
GIT_HOST_PATHS = {"token": "fawkes/tekton-gitops-github-token", "webhookSecret": "fawkes/github-webhook-secret"}
# The key each app reads, where it is known (the golden-path pipeline reads `token`).
STORED_KEY = {"fawkes/tekton-gitops-github-token": "token"}
OPENBAO = {"kind": "openbao", "address": "http://openbao.openbao.svc:8200", "mount": "secret"}
HEADER = "# Written by scripts/configure.py (#3080). Rerun it, or edit by hand against\n"
HEADER += "# schemas/fawkes-config.v1alpha1.schema.json. Secrets are OpenBao paths, never values.\n"


class UsageError(Exception):
    """An answer the command cannot use; the message never repeats an answer's value."""


def asker(answers: dict[str, str] | None) -> Callable[[str, str, str | None], str]:
    """Return ask(key, prompt, default): from the answers file if given, else from stdin."""

    def ask(key: str, prompt: str, default: str | None) -> str:
        if answers is not None:
            value = answers.get(key, default)
        else:
            shown = f" [{default}]" if default else ""
            print(f"{prompt}{shown}: ", end="", file=sys.stderr, flush=True)
            line = sys.stdin.readline()
            value = line.strip() or default
        if value is None:
            raise UsageError(f"no answer for {key}")
        return value

    return ask


def build(ask: Callable[[str, str, str | None], str]) -> tuple[dict, list[str]]:
    """The config, and the OpenBao paths it names (names only, never values)."""
    config: dict = {"schemaVersion": "v1alpha1"}
    paths = list(GIT_HOST_PATHS.values())
    name = ask("name", "Deployment name, a DNS label (for example acme-dev)", None)
    config["deployment"] = {"name": name, "environment": ask("environment", "Environment", "dev")}
    base = ask("domain", "Base domain the platform is served under (for example platform.example.com)", None)
    config["domain"] = {"base": base, "tlsIssuer": ask("tlsIssuer", "cert-manager ClusterIssuer", "letsencrypt-prod")}
    cloud = {"provider": ask("cloud", "Cloud: azure, aws or none (an existing cluster)", "azure")}
    if cloud["provider"] != "none":
        region = ask("region", "Cloud region (for example westeurope)", "")
        if region:
            cloud["region"] = region
    config["cloud"] = cloud
    kind = ask("gitHost", "Git host: github", "github")
    org = ask("gitOrg", "Git organisation or user that holds your repos", None)
    config["gitHost"] = {"kind": kind, "org": org, "secretRefs": dict(GIT_HOST_PATHS)}
    config["registry"] = {"host": ask("registryHost", "Container registry host", "ghcr.io")}
    registry_org = ask("registryOrg", "Registry organisation (blank for none)", "")
    if registry_org:
        config["registry"]["org"] = registry_org
    config["secretStore"] = dict(OPENBAO)
    prompt = "Services to set, as name=mode, comma-separated (self-hosted, saas or disabled; blank: Fawkes defaults)"
    services: dict = {}
    for item in filter(None, (part.strip() for part in ask("services", prompt, "").split(","))):
        service, sep, mode = (part.strip() for part in item.partition("="))
        if not sep or not service or not mode:
            raise UsageError(f"services: expected name=mode, got {item!r}")
        services[service] = {"mode": mode}
        if mode == "saas":
            services[service]["endpoint"] = ask(f"{service}.endpoint", f"{service} SaaS URL (https://...)", None)
            path = ask(f"{service}.secretRef", f"{service}: OpenBao path of its token", f"fawkes/{service}-token")
            services[service]["secretRefs"] = [path]
            paths.append(path)
    if services:
        config["services"] = services
    return config, paths


def shown(path: Path) -> str:
    """A path as the owner types it from here: ./fawkes-src/scripts, or absolute when it is not below here."""
    rel = os.path.relpath(path)
    return str(path) if rel.startswith("..") else f"./{rel}"


def put_lines(paths: list[str]) -> list[str]:
    """One put-secret.sh line per OpenBao path the scripts do not generate. Values come from stdin."""
    generated = re.findall(r"^store (\S+) (\S+)", (SCRIPTS / "store-secrets.sh").read_text(), flags=re.MULTILINE)
    scripts = shown(SCRIPTS)
    lines = []
    for path in dict.fromkeys(paths):
        namespace, _, name = path.partition("/")
        if (namespace, name) not in generated:
            lines.append(f"  {scripts}/put-secret.sh {namespace} {name} {STORED_KEY.get(path, '<key>')}=-")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--answers", type=Path, help="YAML file of answers instead of prompts")
    parser.add_argument("--output", type=Path, default=Path("fawkes.config.yaml"))
    parser.add_argument("--force", action="store_true", help="replace an existing file that differs")
    args = parser.parse_args()
    try:
        answers = None
        if args.answers:
            loaded = yaml.safe_load(args.answers.read_text()) or {}
            if not isinstance(loaded, dict):
                raise UsageError(f"{args.answers}: expected a mapping of answers")
            answers = {str(key): str(value) for key, value in loaded.items()}
            unknown = [k for k in answers if k not in ANSWER_KEYS and not re.fullmatch(r"\S+\.(endpoint|secretRef)", k)]
            if unknown:
                raise UsageError(f"{args.answers}: not a question: {', '.join(sorted(unknown))}")
        config, paths = build(asker(answers))
    except (OSError, yaml.YAMLError, UsageError) as err:
        print(f"configure: {err}; nothing written", file=sys.stderr)
        return 2
    text = HEADER + yaml.safe_dump(config, sort_keys=False, default_flow_style=False)
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "fawkes.config.yaml"
        candidate.write_text(text)
        validator = [sys.executable, str(SCRIPTS / "validate-config.py"), str(candidate)]
        check = subprocess.run(validator, capture_output=True, text=True, check=False)
    if check.returncode != 0:
        print(check.stdout + check.stderr, end="", file=sys.stderr)
        print(f"configure: these answers do not make a valid config; {args.output} not written", file=sys.stderr)
        return check.returncode
    if args.output.exists() and args.output.read_text() == text:
        print(f"unchanged {args.output}")
    elif args.output.exists() and not args.force:
        print(f"configure: {args.output} exists with other values; rerun with --force to replace it", file=sys.stderr)
        return 1
    else:
        args.output.write_text(text)
        print(f"wrote {args.output}")
    supply = put_lines(paths)
    if supply:
        print("Secrets to put in yourself once OpenBao runs (each reads the value from stdin; none is asked for here):")
        print("\n".join(supply))
    render = shown(SCRIPTS / "render-config.py")
    print(f"Next: commit {args.output}, then render it: python3 {render} {args.output} [--root DIR]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
