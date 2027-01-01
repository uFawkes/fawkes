"""Read a service's events from GitHub, Tekton and Argo CD (#3177). Read-only.

Everything or nothing: a failed or cut-off read raises, so that it is never taken for "nothing happened".
"""

from __future__ import annotations

import ssl
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
import yaml

from app.vsm.collector.value_stream import Build, Change, Path, Sync, paths

TIMEOUT_SECONDS = 30
GITHUB_URL = "https://api.github.com/graphql"
BASE_DEPLOYMENT = "base/deployment.yaml"

MAIN_QUERY = """query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) { nameWithOwner ref(qualifiedName: "refs/heads/main") { target {
    ... on Commit { history(first: 100, after: $after) { nodes { oid } pageInfo { hasNextPage endCursor } } }
  } } }
}"""
CHANGES_QUERY = """query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) { nameWithOwner
    pullRequests(states: [OPEN, MERGED], baseRefName: "main", first: 50, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title createdAt mergedAt mergeCommit { oid }
        closingIssuesReferences(first: 10) { nodes { createdAt } }
        commits(first: 100) { nodes { commit { authoredDate } } }
      }
    }
  }
}"""


@dataclass(frozen=True)
class Service:
    """A service on a golden path. Its GitOps repo and Argo CD applications are named after its repo."""

    repo: str
    image: str

    @property
    def name(self) -> str:
        return self.repo.split("/")[1]


def _date(value: str) -> datetime:
    return datetime.fromisoformat(value)


class GitHub:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None) -> None:
        headers = {"Authorization": f"Bearer {token}"}
        self._client = httpx.Client(headers=headers, timeout=TIMEOUT_SECONDS, transport=transport)

    def _repository(self, repo: str, query: str, **variables: str | None) -> dict[str, Any]:
        owner, name = repo.split("/")
        body = {"query": query, "variables": {"owner": owner, "name": name, **variables}}
        try:
            reply = self._client.post(GITHUB_URL, json=body).raise_for_status().json()
        except httpx.HTTPError as error:
            raise RuntimeError(f"reading {repo} from GitHub failed: {error}") from error
        if reply.get("errors"):  # GraphQL reports failures in a 200 reply
            raise RuntimeError(f"reading {repo} from GitHub failed: {[e['message'] for e in reply['errors']]}")
        repository = reply["data"]["repository"]
        if repository["nameWithOwner"] != repo:
            raise RuntimeError(f"GitHub reports {repo} as {repository['nameWithOwner']}; update the configured name")
        return repository

    def main_shas(self, repo: str) -> list[str]:
        """main's history, oldest first."""
        shas: list[str] = []
        after = None
        while True:
            page = self._repository(repo, MAIN_QUERY, after=after)["ref"]["target"]["history"]
            shas += [commit["oid"] for commit in page["nodes"]]
            if not page["pageInfo"]["hasNextPage"]:
                return shas[::-1]
            after = page["pageInfo"]["endCursor"]

    def changes(self, repo: str) -> Iterator[Change]:
        """Every open or merged pull request into main."""
        after = None
        while True:
            page = self._repository(repo, CHANGES_QUERY, after=after)["pullRequests"]
            for pull in page["nodes"]:
                issues = [_date(issue["createdAt"]) for issue in pull["closingIssuesReferences"]["nodes"]]
                # Authored, not committed: a rebase rewrites the committed date.
                commits = [_date(node["commit"]["authoredDate"]) for node in pull["commits"]["nodes"]]
                yield Change(
                    number=pull["number"],
                    title=pull["title"],
                    issue_created_at=min(issues, default=None),
                    first_commit_at=min(commits, default=_date(pull["createdAt"])),
                    opened_at=_date(pull["createdAt"]),
                    merged_at=_date(pull["mergedAt"]) if pull["mergedAt"] else None,
                    merge_sha=pull["mergeCommit"]["oid"] if pull["mergeCommit"] else None,
                )
            if not page["pageInfo"]["hasNextPage"]:
                return
            after = page["pageInfo"]["endCursor"]

    def image_tags(self, service: Service, overlay: str, revisions: list[str]) -> list[str]:
        """The service's image tag at each GitOps revision: the overlay's pin, or else the one in base/."""
        if not revisions:
            return []
        files = " ".join(
            f'k{i}: object(expression: "{revision}:{overlay}/kustomization.yaml") {{ ... on Blob {{ text }} }} '
            f'b{i}: object(expression: "{revision}:{BASE_DEPLOYMENT}") {{ ... on Blob {{ text }} }}'
            for i, revision in enumerate(revisions)
        )
        query = f"query($owner: String!, $name: String!) {{ repository(owner: $owner, name: $name) {{ nameWithOwner {files} }} }}"
        found = self._repository(f"{service.repo}-gitops", query)
        return [
            _image_tag(service.image, revision, (found[f"k{i}"] or {}).get("text"), (found[f"b{i}"] or {}).get("text"))
            for i, revision in enumerate(revisions)
        ]


def _image_tag(image: str, revision: str, kustomization: str | None, deployment: str | None) -> str:
    for pin in (yaml.safe_load(kustomization or "") or {}).get("images", []):
        if pin["name"] == image and pin.get("newTag"):
            return str(pin["newTag"])
    for line in (deployment or "").splitlines():
        key, _, value = line.strip().removeprefix("- ").partition(" ")
        if key == "image:" and value.startswith(f"{image}:"):
            return value.removeprefix(f"{image}:")
    raise ValueError(f"GitOps revision {revision} names no tag for {image}")


class Kubernetes:
    def __init__(
        self,
        url: str,
        token: str | None = None,
        ca_file: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        verify = ssl.create_default_context(cafile=ca_file) if ca_file else True
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._client = httpx.Client(
            base_url=url, headers=headers, verify=verify, timeout=TIMEOUT_SECONDS, transport=transport
        )

    def _get(self, path: str) -> dict[str, Any]:
        try:
            return self._client.get(path).raise_for_status().json()
        except httpx.HTTPError as error:
            raise RuntimeError(f"reading {path} from Kubernetes failed: {error}") from error

    def builds(self, namespace: str) -> list[Build]:
        """Every started pipeline run that names the commit it builds."""
        found = []
        for run in self._get(f"/apis/tekton.dev/v1/namespaces/{namespace}/pipelineruns")["items"]:
            params = {param["name"]: param["value"] for param in run["spec"].get("params", [])}
            started = run.get("status", {}).get("startTime")
            if started and "revision" in params:
                found.append(Build(params["revision"], _date(started)))
        return found

    def sync_history(self, application: str) -> tuple[str, list[dict[str, Any]]]:
        """The application's path in its GitOps repo, and its syncs."""
        found = self._get(f"/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/{application}")
        return found["spec"].get("source", {}).get("path", ""), found.get("status", {}).get("history", [])


def read_paths(service: Service, github: GitHub, kubernetes: Kubernetes, builds: list[Build]) -> list[Path]:
    """Each change's path through the six stages."""

    def syncs(environment: str) -> list[Sync]:
        overlay, history = kubernetes.sync_history(f"{service.name}-{environment}")
        tags = github.image_tags(service, overlay, [entry["revision"] for entry in history])
        return [Sync(tag, _date(entry["deployedAt"])) for tag, entry in zip(tags, history, strict=True)]

    main_shas = github.main_shas(service.repo)
    changes = list(github.changes(service.repo))
    return paths(main_shas, changes, builds, staging=syncs("staging"), production=syncs("prod"))
