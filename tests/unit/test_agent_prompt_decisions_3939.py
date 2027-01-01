"""Owner decisions of 31 Dec 2026 on the 3939 prompt audit (questions 1 to 3)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = (ROOT / "AGENTS.md").read_text()
BUILDER = (ROOT / ".agents" / "agents" / "builder.md").read_text()


def test_labels_rule_is_the_kubernetes_recommended_set() -> None:
    # Question 1: app.kubernetes.io/* is the rule, as most manifests and the chart skills use.
    assert "managed-by: fawkes" not in AGENTS
    assert "app.kubernetes.io/name" in AGENTS
    assert "app.kubernetes.io/managed-by" in AGENTS


def test_builder_does_not_require_a_task_list() -> None:
    # Question 2: plans never list tasks (AGENTS.md section 9), so the builder must not require one.
    assert "never list tasks" in AGENTS
    assert "tasks.json" not in BUILDER
    assert "task list" not in BUILDER


def test_superpowers_output_folder_is_allowed() -> None:
    # Question 3: superpowers brainstorming and writing-plans may write under docs/superpowers/.
    section_2 = AGENTS.split("## 2. How to Work", 1)[1].split("\n## 3.", 1)[0]
    assert "docs/superpowers/" in section_2
