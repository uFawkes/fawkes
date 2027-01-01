"""Reading a service's events from GitHub, Tekton and Argo CD (#3177)."""

import json
from datetime import UTC, datetime

import httpx
import pytest
from app.vsm.collector.sources import GitHub, Kubernetes, Service, read_paths

SERVICE = Service(repo="acme/orders", image="registry.example.com/orders")
A, B = "a" * 40, "b" * 40


def pull(number: int, **fields: object) -> dict:
    return {
        "number": number,
        "title": f"change {number}",
        "createdAt": "2026-12-01T03:00:00Z",
        "mergedAt": "2026-12-01T07:00:00Z",
        "mergeCommit": {"oid": B},
        "closingIssuesReferences": {"nodes": []},
        "commits": {"nodes": [{"commit": {"authoredDate": "2026-12-01T02:00:00Z"}}]},
        **fields,
    }


def page(nodes: list, cursor: str | None = None) -> dict:
    return {"nodes": nodes, "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}}


def github(*replies: dict, seen: list | None = None) -> GitHub:
    """A GitHub that answers each request with the next reply."""
    queue = list(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json=queue.pop(0))

    return GitHub("token", transport=httpx.MockTransport(handle))


def repository(**fields: object) -> dict:
    return {"data": {"repository": {"nameWithOwner": "acme/orders", **fields}}}


def gitops(**files: object) -> dict:
    return repository(nameWithOwner="acme/orders-gitops", **files)


def history(*shas: str, cursor: str | None = None) -> dict:
    return repository(ref={"target": {"history": page([{"oid": sha} for sha in shas], cursor)}})


def test_main_is_read_to_the_end_and_returned_oldest_first() -> None:
    seen: list = []
    client = github(history(B, cursor="next"), history(A), seen=seen)
    assert client.main_shas("acme/orders") == [A, B]
    assert [request["variables"]["after"] for request in seen] == [None, "next"]


def test_changes_carry_the_oldest_issue_and_the_first_commit() -> None:
    issues = [{"createdAt": "2026-11-30T09:00:00Z"}, {"createdAt": "2026-11-29T09:00:00Z"}]
    commits = [{"commit": {"authoredDate": f"2026-12-01T0{hour}:00:00Z"}} for hour in (2, 1)]
    client = github(
        repository(
            pullRequests=page(
                [
                    pull(1, closingIssuesReferences={"nodes": issues}, commits={"nodes": commits}),
                    pull(2, mergedAt=None, mergeCommit=None),
                ]
            )
        )
    )
    merged, still_open = client.changes("acme/orders")
    assert merged.issue_created_at == datetime(2026, 11, 29, 9, tzinfo=UTC)
    assert merged.first_commit_at == datetime(2026, 12, 1, 1, tzinfo=UTC)
    assert (still_open.merge_sha, still_open.merged_at, still_open.issue_created_at) == (None, None, None)


def test_an_error_in_a_200_reply_is_raised() -> None:
    with pytest.raises(RuntimeError, match="rate limited"):
        github({"errors": [{"message": "rate limited"}]}).main_shas("acme/orders")


def test_a_renamed_repo_is_an_error() -> None:
    # GitHub answers the old name with the new repo; the Argo CD names and image would no longer match.
    with pytest.raises(RuntimeError, match="acme/old"):
        github(history(A)).main_shas("acme/old")


def test_the_tag_comes_from_the_overlay_or_else_the_base() -> None:
    pinned = "images:\n  - name: registry.example.com/orders\n    newTag: '1234567'\n"
    base = "      containers:\n        - name: orders\n          image: registry.example.com/orders:89abcde\n"
    reply = gitops(k0={"text": pinned}, b0={"text": base}, k1={"text": "resources: [../../base]\n"}, b1={"text": base})
    assert github(reply).image_tags(SERVICE, "overlays/beta", ["r1", "r2"]) == ["1234567", "89abcde"]


def test_a_revision_that_names_no_tag_is_an_error() -> None:
    with pytest.raises(ValueError, match="r1"):
        github(gitops(k0=None, b0=None)).image_tags(SERVICE, "overlays/beta", ["r1"])


def kubernetes(replies: dict[str, dict]) -> Kubernetes:
    def handle(request: httpx.Request) -> httpx.Response:
        body = replies.get(request.url.path)
        return httpx.Response(200, json=body) if body is not None else httpx.Response(404, json={})

    return Kubernetes("http://cluster", transport=httpx.MockTransport(handle))


RUNS = "/apis/tekton.dev/v1/namespaces/fawkes/pipelineruns"
APPS = "/apis/argoproj.io/v1alpha1/namespaces/argocd/applications"


def application(*history_entries: dict) -> dict:
    return {"spec": {"source": {"path": "overlays/beta"}}, "status": {"history": list(history_entries)}}


def test_builds_are_the_started_runs_that_name_a_commit() -> None:
    run = {"spec": {"params": [{"name": "revision", "value": A}]}, "status": {"startTime": "2026-12-01T07:00:05Z"}}
    other = {"spec": {}, "status": {"startTime": "2026-12-01T07:00:05Z"}}
    queued = {"spec": run["spec"], "status": {}}
    [build] = kubernetes({RUNS: {"items": [run, other, queued]}}).builds("fawkes")
    assert (build.revision, build.started_at) == (A, datetime(2026, 12, 1, 7, 0, 5, tzinfo=UTC))


def test_a_missing_application_is_an_error() -> None:
    with pytest.raises(RuntimeError, match="orders-prod"):
        kubernetes({}).sync_history("orders-prod")


def test_an_application_that_never_synced_has_no_history() -> None:
    assert kubernetes({f"{APPS}/orders-prod": {"spec": {}, "status": {}}}).sync_history("orders-prod") == ("", [])


def test_a_service_is_read_from_all_three_sources() -> None:
    first = {"revision": "g1", "deployedAt": "2026-12-01T00:00:00Z"}
    second = {"revision": "g2", "deployedAt": "2026-12-01T08:00:00Z"}
    cluster = kubernetes({f"{APPS}/orders-staging": application(first, second), f"{APPS}/orders-prod": application()})
    tags = [f"images: [{{name: {SERVICE.image}, newTag: '{sha[:7]}'}}]" for sha in (A, B)]
    client = github(
        history(B, A),
        repository(pullRequests=page([pull(1)])),
        gitops(k0={"text": tags[0]}, b0=None, k1={"text": tags[1]}, b1=None),
    )
    [path] = read_paths(SERVICE, client, cluster, builds=[])
    assert list(path.entered) == ["Commit", "Pull request", "Build", "Deploy to staging"]
    assert path.entered["Deploy to staging"] == datetime(2026, 12, 1, 8, tzinfo=UTC)
