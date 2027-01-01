"""Collect every service's value stream once: python -m app.vsm.collector (#3177).

Environment: VSM_SERVICES (repos, comma-separated), VSM_IMAGE_PREFIX, GH_TOKEN, the VSM database settings, and
VSM_PIPELINE_NAMESPACE (default fawkes). It uses the pod's own service account.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Mapping
from pathlib import Path as File

from app.vsm import database
from app.vsm.collector.sources import GitHub, Kubernetes, Service, read_paths
from app.vsm.collector.store import store
from app.vsm.collector.value_stream import Build

logger = logging.getLogger("vsm.collector")
SERVICE_ACCOUNT = File("/var/run/secrets/kubernetes.io/serviceaccount")


def services(environment: Mapping[str, str]) -> list[Service]:
    prefix = environment["VSM_IMAGE_PREFIX"]
    repos = [repo.strip() for repo in environment["VSM_SERVICES"].split(",")]
    return [Service(repo, f"{prefix}/{repo.split('/')[1]}") for repo in repos]


def collect(found: list[Service], github: GitHub, kubernetes: Kubernetes, builds: list[Build]) -> int:
    """Read and store each service. Returns how many failed; one failure does not stop the others."""
    failed = 0
    for service in found:
        try:
            changes = read_paths(service, github, kubernetes, builds)
            with database.SessionLocal() as session:
                store(session, service, changes)
            logger.info("%s: %d changes", service.name, len(changes))
        except Exception:
            failed += 1
            logger.exception("%s: not updated", service.name)
    return failed


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    kubernetes = Kubernetes(
        "https://kubernetes.default.svc",
        token=(SERVICE_ACCOUNT / "token").read_text().strip(),
        ca_file=str(SERVICE_ACCOUNT / "ca.crt"),
    )
    builds = kubernetes.builds(os.environ.get("VSM_PIPELINE_NAMESPACE", "fawkes"))
    return 1 if collect(services(os.environ), GitHub(os.environ["GH_TOKEN"]), kubernetes, builds) else 0


if __name__ == "__main__":
    sys.exit(main())
