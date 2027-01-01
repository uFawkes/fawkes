"""Change lead time of the measured golden-path services, read and summarised (#3671, batch 2).

Reads GitHub (main's history, merged pull requests, the prod pin at each gitops revision) and the Argo CD
production Application, with the pod's own token (platform/apps/dora-metrics/rbac.yaml). The value is the
median over the changes first deployed in the window: the first production deploy carried months of history,
which would swamp an average. No deployed change means no value, never zero.
"""

from __future__ import annotations

import json
import ssl
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from urllib.request import Request, urlopen

from .collectors.github import GH_TIMEOUT_SECONDS, GitHubCollector
from .lead_time import Change, ProdSync, lead_times
from .prod_syncs import prod_syncs

TOKEN_DIR = Path("/var/run/secrets/kubernetes.io/serviceaccount")
APPLICATIONS_URL = "https://kubernetes.default.svc/apis/argoproj.io/v1alpha1/namespaces/argocd/applications"


@dataclass(frozen=True)
class Measured:
    median_hours: float | None
    changes: int
    waiting: int


def read_application(name: str, token_dir: Path = TOKEN_DIR) -> dict:
    try:
        token = (token_dir / "token").read_text().strip()
        context = ssl.create_default_context(cafile=str(token_dir / "ca.crt"))
        request = Request(f"{APPLICATIONS_URL}/{name}", headers={"Authorization": f"Bearer {token}"})
        with urlopen(request, context=context, timeout=GH_TIMEOUT_SECONDS) as response:
            return json.load(response)
    except OSError as error:  # HTTPError and URLError are OSErrors
        raise RuntimeError(f"reading Argo CD Application {name} failed: {error}") from error


def read_gitops_file(repo: str, revision: str, path: str) -> str:
    try:
        return subprocess.run(
            ["gh", "api", f"repos/{repo}/contents/{path}?ref={revision}", "-H", "Accept: application/vnd.github.raw"],
            capture_output=True,
            text=True,
            check=True,
            timeout=GH_TIMEOUT_SECONDS,
        ).stdout
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"reading {repo} {path} at {revision} failed: {error.stderr}") from error


def summarise(
    main_shas: list[str],
    changes: list[Change],
    syncs: list[ProdSync],
    now: datetime,
    window: timedelta = timedelta(days=30),
) -> Measured:
    result = lead_times(main_shas, changes, syncs)
    started = {c.pr: c.first_commit_at for c in changes}
    hours = [
        lead.total_seconds() / 3600 for pr, lead in result.lead_times.items() if started[pr] + lead >= now - window
    ]
    return Measured(median(hours) if hours else None, len(hours), len(result.waiting))


def measure(service: str) -> Measured:
    repo = f"uFawkes/{service}"
    main_shas, changes = GitHubCollector().read_lead_time_inputs(repo)
    syncs = prod_syncs(
        read_application(f"{service}-prod"),
        f"ghcr.io/paruff/{service}",
        lambda revision, path: read_gitops_file(f"{repo}-gitops", revision, path),
    )
    return summarise(main_shas, changes, syncs, datetime.now(UTC))


def _series(name: str, kind: str, help_text: str, values: dict[str, float]) -> list[str]:
    if not values:
        return []
    samples = [f'{name}{{service="{service}"}} {value}' for service, value in values.items()]
    return [f"# HELP {name} {help_text}", f"# TYPE {name} {kind}", *samples]


def render(measured: dict[str, Measured | None], failures: dict[str, int]) -> list[str]:
    """One block per series, every service in it. A service not read yet has only its failure count."""
    read = {service: m for service, m in measured.items() if m is not None}
    return [
        *_series(
            "fawkes_service_lead_time_refresh_failures_total",
            "counter",
            "Failed lead time refreshes since this process started.",
            {service: failures.get(service, 0) for service in measured},
        ),
        *_series(
            "fawkes_service_changes_waiting",
            "gauge",
            "Merged pull requests not yet in production.",
            {service: m.waiting for service, m in read.items()},
        ),
        *_series(
            "fawkes_service_changes_deployed",
            "gauge",
            "Changes first deployed to production in the last 30 days.",
            {service: m.changes for service, m in read.items()},
        ),
        *_series(
            "fawkes_service_change_lead_time_hours",
            "gauge",
            "Median hours from a change's first commit to its production sync, over changes deployed in the last 30 days.",
            {service: m.median_hours for service, m in read.items() if m.median_hours is not None},
        ),
    ]
