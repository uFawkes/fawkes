"""The DORA dashboard reads correctly: rows hold their own panels, titles fit, no data is not green (#3956),
rate axes stay within 0% to 100% (#3958)."""

import json
from itertools import combinations
from pathlib import Path
from typing import Any

import yaml

CONFIGMAP = (
    Path(__file__).resolve().parents[2] / "platform/apps/grafana-dashboards/dora-metrics-dashboard-configmap.yaml"
)
# A stat title is cut off below this width at a 1600px window; two thirds of the row per panel is plenty.
MIN_METRIC_WIDTH = 8


def _panels() -> list[dict[str, Any]]:
    data = yaml.safe_load(CONFIGMAP.read_text())["data"]
    (document,) = data.values()
    dashboard = json.loads(document)
    return dashboard.get("dashboard", dashboard)["panels"]


def _box(panel: dict[str, Any]) -> tuple[int, int, int, int]:
    pos = panel["gridPos"]
    return pos["x"], pos["y"], pos["x"] + pos["w"], pos["y"] + pos["h"]


def test_no_two_panels_overlap() -> None:
    overlapping = []
    for first, second in combinations(_panels(), 2):
        ax0, ay0, ax1, ay1 = _box(first)
        bx0, by0, bx1, by1 = _box(second)
        if ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1:
            overlapping.append((first["title"], second["title"]))
    assert overlapping == []


def test_each_row_is_followed_by_its_own_panels() -> None:
    """Panels are listed row by row, so each one must sit below its row header and above the next."""
    panels = _panels()
    rows = [i for i, panel in enumerate(panels) if panel["type"] == "row"]
    for start, end in zip(rows, rows[1:] + [len(panels)]):
        top = panels[start]["gridPos"]["y"]
        bottom = panels[end]["gridPos"]["y"] if end < len(panels) else float("inf")
        assert end > start + 1, f"row {panels[start]['title']!r} is empty"
        for panel in panels[start + 1 : end]:
            assert top < panel["gridPos"]["y"] < bottom, f"{panel['title']!r} is outside {panels[start]['title']!r}"


def test_five_metric_titles_have_room() -> None:
    panels = _panels()
    end = next(i for i, panel in enumerate(panels[1:], 1) if panel["type"] == "row")
    assert [p["title"] for p in panels[1:end] if p["gridPos"]["w"] < MIN_METRIC_WIDTH] == []


def test_no_data_is_not_shown_in_a_pass_colour() -> None:
    """A stat with no value takes its base threshold colour unless a null mapping says otherwise."""
    green_on_empty = []
    for panel in _panels():
        if panel["type"] != "stat":
            continue
        defaults = panel.get("fieldConfig", {}).get("defaults", {})
        steps = defaults.get("thresholds", {}).get("steps", [])
        if not steps or steps[0]["color"] != "green":
            continue
        null_colours = [
            m["options"]["result"].get("color")
            for m in defaults.get("mappings", [])
            if m["type"] == "special" and m["options"]["match"] == "null+nan"
        ]
        if not null_colours or null_colours[0] in (None, "green"):
            green_on_empty.append(panel["title"])
    assert green_on_empty == []


def test_no_title_is_too_long_for_its_panel() -> None:
    """About eight characters of title fit in each of the 24 grid columns at a 1600px window."""
    assert [p["title"] for p in _panels() if len(p["title"]) > p["gridPos"]["w"] * 8] == []


def test_rate_axes_stay_between_0_and_100_percent() -> None:
    """An unbounded percentunit axis runs to 10000% when every value is 0 (#3958); a rate is 0 to 1."""
    unbounded = []
    for panel in _panels():
        defaults = panel.get("fieldConfig", {}).get("defaults", {})
        if panel["type"] == "timeseries" and defaults.get("unit") == "percentunit":
            if (defaults.get("min"), defaults.get("max")) != (0, 1):
                unbounded.append(panel["title"])
    assert unbounded == []
