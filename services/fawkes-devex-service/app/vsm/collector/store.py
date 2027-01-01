"""Store each change's path in the VSM database (#3177). Safe to repeat."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.vsm.collector.sources import Service
from app.vsm.collector.value_stream import PRODUCTION, Path
from app.vsm.models import Stage, StageTransition, WorkItem, WorkItemType


def _type(title: str) -> WorkItemType:
    """From the title's conventional commit type."""
    if title.startswith("feat"):
        return WorkItemType.FEATURE
    return WorkItemType.BUG if title.startswith("fix") else WorkItemType.TASK


def store(session: Session, service: Service, found: list[Path]) -> None:
    """Add what is new. A stage's first recorded date stays, because the sources forget old runs and syncs.

    An unfinished change that is no longer found was closed without merging, or was deployed at an unknown date: it
    is removed, so that it does not count as work in progress for ever. Delivered changes are kept.
    """
    stages = {stage.name: stage.id for stage in session.query(Stage)}
    prefix = f"{service.repo}#"
    query = session.query(WorkItem).filter(WorkItem.external_id.startswith(prefix, autoescape=True))
    known = {item.external_id: item for item in query}

    for path in found:
        item = known.pop(f"{prefix}{path.number}", None)
        if item is None:
            item = WorkItem(external_id=f"{prefix}{path.number}", component=service.name, type=_type(path.title))
            session.add(item)
        item.title = path.title[:500]
        item.created_at = min(path.entered.values())
        recorded = {transition.to_stage_id for transition in item.transitions}
        previous = None
        for name, entered_at in path.entered.items():
            if stages[name] not in recorded:
                item.transitions.append(
                    StageTransition(from_stage_id=previous, to_stage_id=stages[name], timestamp=entered_at)
                )
            previous = stages[name]

    for item in known.values():
        if stages[PRODUCTION] not in {transition.to_stage_id for transition in item.transitions}:
            session.delete(item)
    session.commit()
