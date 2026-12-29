#!/usr/bin/env python3
"""Write this deployment's values from fawkes.config.yaml into the manifests that hold them (#3078, ADR-045).

First slice: the Tekton webhook Ingress (host hooks.<domain.base> and issuer domain.tlsIssuer) and the
platform-endpoints ConfigMap that points Backstage at it. Second slice: that Ingress's source allowlist, the
webhook ranges of gitHost.kind. Third slice: the Backstage and Grafana hosts, backstage.<domain.base> and
grafana.<domain.base>, in their Ingress and in the URLs each app serves itself at, and the issuer of the Backstage,
Grafana and Argo CD Ingresses, domain.tlsIssuer. Fourth slice: the golden-path
triggers build for amd64 and arm64 only when cluster.architectures lists both (the default), because a build that
waits for a node the cluster does not have times out (#3506). Only the lines below are rewritten; each must match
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
BACKSTAGE = "backstage.{base}"
GRAFANA = "grafana.{base}"
ARGOCD = "argocd.{base}"
# Webhook source ranges per gitHost.kind, for the Ingress allowlist. GitHub's come from `gh api meta --jq .hooks`;
# refresh them here, then render, if deliveries start returning 403. The HMAC check still authenticates each push.
WEBHOOK_RANGES = {
    "github": "9.234.106.48/28,9.234.98.160/28,9.234.98.176/28,192.30.252.0/22,185.199.108.0/22,140.82.112.0/20,"
    "143.55.64.0/20,2a0a:a440::/29,2606:50c0::/32",
}
# file -> (pattern, value); groups 1 and 2 are kept and the text between them becomes the rendered value.
TARGETS: dict[str, list[tuple[str, str]]] = {
    "platform/apps/backstage/platform-endpoints.yaml": [
        (r"^(  tekton-webhook-url: https://)[^/\s]+(/tekton-webhook)$", HOOKS),
    ],
    "platform/apps/backstage/backstage-application.yaml": [
        (r"^(            app:\n              baseUrl: https://)\S+()$", BACKSTAGE),
        (r"^(            backend:\n              baseUrl: https://)\S+()$", BACKSTAGE),
        (r"^(                origin: https://)\S+()$", BACKSTAGE),
        (r"^(                    metadataUrl: https://)[^/\s]+(/api/dex/\.well-known/openid-configuration)$", ARGOCD),
        (r"^(          host: )\S+()$", BACKSTAGE),
        (r"^(            cert-manager\.io/cluster-issuer: )\S+()$", "{issuer}"),
    ],
    "platform/apps/prometheus/prometheus-application.yaml": [
        (r"^(            hosts:\n              - )\S+()$", GRAFANA),
        (r"^(                hosts:\n                  - )\S+()$", GRAFANA),
        (r"^(              root_url: https://)\S+()$", GRAFANA),
        (r"^(              auth_url: https://)[^/\s]+(/api/dex/auth)$", ARGOCD),
        (r"^(              token_url: https://)[^/\s]+(/api/dex/token)$", ARGOCD),
        (r"^(              api_url: https://)[^/\s]+(/api/dex/userinfo)$", ARGOCD),
        (r"^(              cert-manager\.io/cluster-issuer: )\S+()$", "{issuer}"),
    ],
    "infra/azure-argocd/values-aks.yaml": [
        (r"^(  domain: )\S+()$", ARGOCD),
        (r"^(    hosts:\n      - )\S+()$", ARGOCD),
        (r"^(    url: https://)\S+()$", ARGOCD),
        (r"^(            - https://)[^/\s]+(/login/generic_oauth)$", GRAFANA),
        (r"^(            - https://)[^/\s]+(/api/auth/oidc/handler/frame)$", BACKSTAGE),
        (r"^(      cert-manager\.io/cluster-issuer: )\S+()$", "{issuer}"),
    ],
    "platform/apps/tekton/eventlistener-github-skeleton.yaml": [
        (r"^(# https://)[^/\s]+(/tekton-webhook \(#3055, )", HOOKS),
        (r"^(    cert-manager\.io/cluster-issuer: )\S+()$", "{issuer}"),
        (r'^(    nginx\.ingress\.kubernetes\.io/whitelist-source-range: ")[^"\n]*(")$', "{ranges}"),
        (r"^(  tls:\n    - hosts:\n        - )\S+()$", HOOKS),
        (r"^(    - host: )\S+()$", HOOKS),
    ],
}

LISTENER = "platform/apps/tekton/eventlistener-github-skeleton.yaml"
# A PipelineRun that builds for both architectures carries these lines just before its pipelineRef.
BUILD_ANCHOR = "        pipelineRef:\n"
BUILD_PARAM = """          # One image for amd64 and arm64 (#3506). A push then needs a node of each, so a cluster
          # with one architecture must drop this and taskRunSpecs.
          - name: multi-arch
            value: "true"
"""
BUILD_PLACEMENT = """          - pipelineTaskName: build-{arch}
            podTemplate:
              nodeSelector:
                kubernetes.io/arch: {arch}
              tolerations:
                - key: fawkes.io/arch
                  operator: Equal
                  value: {arch}
                  effect: NoSchedule
"""
BUILD_BLOCK = (
    BUILD_PARAM
    + "        # The only override the admission policy allows: each build on its own architecture.\n"
    + "        taskRunSpecs:\n"
    + "".join(BUILD_PLACEMENT.format(arch=arch) for arch in ("amd64", "arm64"))
)


def render_builds(text: str, architectures: list[str]) -> str:
    """Add or remove the two-architecture lines in every PipelineRun the listener's templates start."""
    plain = text.replace(BUILD_BLOCK, "")
    if "name: multi-arch" in plain or "taskRunSpecs:\n" in plain:
        raise ValueError(f"{LISTENER}: the two-architecture lines differ from the ones this script writes")
    runs = plain.count(BUILD_ANCHOR)
    if not runs:
        raise ValueError(f"{LISTENER}: found no pipelineRef to build for")
    if len(architectures) == 1:
        return plain
    return plain.replace(BUILD_ANCHOR, BUILD_BLOCK + BUILD_ANCHOR)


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
    config = yaml.safe_load(args.config.read_text())
    domain = config["domain"]
    values = {
        "base": domain["base"],
        "issuer": domain["tlsIssuer"],
        "ranges": WEBHOOK_RANGES[config["gitHost"]["kind"]],
    }
    try:
        rendered = {rel: render((args.root / rel).read_text(), rules, values, rel) for rel, rules in TARGETS.items()}
        architectures = config.get("cluster", {}).get("architectures", ["amd64", "arm64"])
        rendered[LISTENER] = render_builds(rendered[LISTENER], architectures)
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
