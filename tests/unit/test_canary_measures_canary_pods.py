"""The canary's error-rate check reads the canary pods only, not the stable ones beside them (#3936)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SKELETON = ROOT / "templates/python-service/gitops-skeleton/base"


def _docs(path: Path) -> list[dict]:
    text = path.read_text().replace("${{ values.name }}", "svc").replace("${{ values.port }}", "8000")
    return [d for d in yaml.safe_load_all(text) if d]


def _rendered_query() -> str:
    """The error-rate query as Argo Rollouts runs it, with the Rollout's own args filled in."""
    rollout = next(d for d in _docs(SKELETON / "deployment.yaml") if d["kind"] == "Rollout")
    args = {a["name"]: a for a in rollout["spec"]["strategy"]["canary"]["analysis"]["args"]}
    assert args["canary-hash"]["valueFrom"] == {"podTemplateHashValue": "Latest"}
    template = next(d for d in _docs(SKELETON / "analysis.yaml") if d["metadata"]["name"] == "svc-canary-success")
    query = template["spec"]["metrics"][0]["provider"]["prometheus"]["query"]
    values = {"service-name": args["service-name"]["value"], "namespace": "default", "canary-hash": "7c9f8d6b5"}
    return re.sub(r"\{\{args\.([\w-]+)\}\}", lambda m: values[m.group(1)], query)


def test_both_halves_of_the_error_rate_select_the_canary_pods_by_template_hash() -> None:
    halves = _rendered_query().split("\n/\n")
    assert len(halves) == 2
    for half in halves:
        assert 'pod=~"svc-7c9f8d6b5-.+"' in half


def test_a_stable_pod_name_does_not_match_the_canary_selector() -> None:
    found = re.search(r'pod=~"([^"]+)"', _rendered_query())
    assert found
    pattern = found.group(1)
    assert re.fullmatch(pattern, "svc-7c9f8d6b5-x2k9q")
    assert not re.fullmatch(pattern, "svc-54d7b9c8f-p4m2z")
