"""docs/reference/supported-tools.md claims no more than what ships (#3179, AC-CP-04).

Each depth is worked out from a shipped file, then compared with the doc's table:
- link: the category has a link in the template a team copies into its repo
- status: the portal's configuration has a proxy endpoint to read from the tool
- DORA: a live Prometheus rule reads the series the tool's deploys end up in
"""

import re
from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/reference/supported-tools.md"
REGISTER_DOC = ROOT / "docs/how-to/register-an-existing-repo.md"
ENTITY = ROOT / "templates/register-existing-repo/catalog-info.yaml"
PROMETHEUS = ROOT / "platform/apps/prometheus/prometheus-application.yaml"
BACKSTAGE = ROOT / "platform/apps/backstage/backstage-application.yaml"

# The series each tool's deploys or runs end up in. Every other CI or CD tool has to send deploy events.
NATIVE_SERIES = {
    "Argo CD": "argocd_app_sync_total",
    "Tekton": "tekton_pipelines_controller_pipelinerun_duration_seconds_bucket",
}
# Fawkes's own value stream API (#3177): the portal reads it, but it is not one of a team's tools.
OWN_API = "http://devex-service.fawkes.svc/vsm"
EVENT_SERIES = "cdevents_service_deployed_total"


def _table(text: str, header: str) -> list[list[str]]:
    lines = text.split(header, 1)[1].splitlines()[2:]
    rows = []
    for line in lines:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


@cache
def documented() -> dict[tuple[str, str], tuple[set[str], str]]:
    """(link type, tool) -> (depths, standard)."""
    rows = _table(DOC.read_text(), "| Tool | Link type | Depth | Standard |")
    return {(kind.strip("`"), tool): (set(depth.split(", ")), standard) for tool, kind, depth, standard in rows}


def _values(path: Path) -> dict[str, Any]:
    return yaml.safe_load(yaml.safe_load(path.read_text())["spec"]["source"]["helm"]["values"])


def _find(obj: Any, key: str) -> list[Any]:
    if isinstance(obj, list):
        return [hit for item in obj for hit in _find(item, key)]
    if not isinstance(obj, dict):
        return []
    return [v for k, v in obj.items() if k == key] + [hit for v in obj.values() for hit in _find(v, key)]


def _live_rules() -> str:
    (rule_map,) = _find(_values(PROMETHEUS), "additionalPrometheusRulesMap")
    return "\n".join(str(expr) for expr in _find(rule_map, "expr"))


def _tools_in_the_register_doc() -> set[tuple[str, str]]:
    rows = _table(REGISTER_DOC.read_text(), "| `type` | Category | Examples |")
    named = {(kind.strip("`"), tool) for kind, _, tools in rows for tool in re.split(r", | or | and ", tools)}
    return {(kind, "GitHub Projects" if tool == "Projects" else tool) for kind, tool in named}


def test_the_doc_lists_the_tools_the_registration_guide_names() -> None:
    assert set(documented()) == _tools_in_the_register_doc()


def test_every_tool_has_a_known_depth_and_a_standard() -> None:
    for tool, (depths, standard) in documented().items():
        assert depths and depths <= {"link", "status", "DORA"}, tool
        assert standard, tool


def test_link_depth_matches_the_shipped_template() -> None:
    shipped = {link["type"] for link in yaml.safe_load(ENTITY.read_text())["metadata"]["links"]}
    for (kind, tool), (depths, _) in documented().items():
        assert ("link" in depths) == (kind in shipped), (kind, tool)


def test_status_depth_matches_the_portal_configuration() -> None:
    endpoints = {
        name
        for proxy in _find(_values(BACKSTAGE), "proxy")
        for name, endpoint in proxy.get("endpoints", {}).items()
        if endpoint["target"] != OWN_API
    }
    claimed = {tool for (_, tool), (depths, _) in documented().items() if "status" in depths}
    assert bool(claimed) == bool(endpoints), f"doc claims status for {claimed}; the portal proxies {endpoints}"


def test_dora_depth_matches_the_live_rules() -> None:
    rules = _live_rules()
    for (kind, tool), (depths, standard) in documented().items():
        shipped = kind in {"ci", "cd"} and NATIVE_SERIES.get(tool, EVENT_SERIES) in rules
        assert ("DORA" in depths) == shipped, (kind, tool)
        if kind in {"ci", "cd"} and tool not in NATIVE_SERIES:
            assert "CDEvents" in standard, tool
