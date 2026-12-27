#!/usr/bin/env python3
"""Write this deployment's values from fawkes.config.yaml into the manifests that hold them (#3078, ADR-045).

First slice: the Tekton webhook Ingress (host hooks.<domain.base> and issuer domain.tlsIssuer) and the
platform-endpoints ConfigMap that points Backstage at it. Only the lines below are rewritten; each must match
exactly once, so a manifest that drifts from them stops the render. The config is checked first with
scripts/validate-config.py and an invalid one writes nothing. A second run changes nothing.

Usage: render-config.py CONFIG [--root DIR]   DIR holds the platform/ tree to write (default: this repo).
Exit 0 rendered, 1 invalid config, 2 error. Commit the config and the rendered files together.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
HOOKS = "hooks.{base}"
# file -> (pattern, value); groups 1 and 2 are kept and the text between them becomes the rendered value.
TARGETS: dict[str, list[tuple[str, str]]] = {
    "platform/apps/backstage/platform-endpoints.yaml": [
        (r"^(  tekton-webhook-url: https://)[^/\s]+(/tekton-webhook)$", HOOKS),
    ],
    "platform/apps/tekton/eventlistener-github-skeleton.yaml": [
        (r"^(# https://)[^/\s]+(/tekton-webhook \(#3055, )", HOOKS),
        (r"^(    cert-manager\.io/cluster-issuer: )\S+()$", "{issuer}"),
        (r"^(  tls:\n    - hosts:\n        - )\S+()$", HOOKS),
        (r"^(    - host: )\S+()$", HOOKS),
    ],
}


def render(text: str, rules: list[tuple[str, str]], values: dict[str, str], name: str) -> str:
    for pattern, template in rules:
        value = template.format(**values)
        text, count = re.subn(pattern, rf"\g<1>{value}\g<2>", text, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"{name}: expected one line matching {pattern!r}, found {count}")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("config", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    check = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate-config.py"), str(args.config)], check=False
    )
    if check.returncode != 0:
        print(f"render-config: {args.config} is not valid; nothing rendered", file=sys.stderr)
        return check.returncode
    domain = yaml.safe_load(args.config.read_text())["domain"]
    values = {"base": domain["base"], "issuer": domain["tlsIssuer"]}
    try:
        rendered = {rel: render((args.root / rel).read_text(), rules, values, rel) for rel, rules in TARGETS.items()}
    except (OSError, ValueError) as err:
        print(f"render-config: {err}; nothing rendered", file=sys.stderr)
        return 2
    for rel, text in rendered.items():
        if (args.root / rel).read_text() != text:
            (args.root / rel).write_text(text)
            print(f"rendered {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
