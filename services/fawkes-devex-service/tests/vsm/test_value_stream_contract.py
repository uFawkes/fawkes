"""The value stream contract that the Backstage VSM page reads (#3177, AC-CP-05)."""

from datetime import datetime, timedelta, timezone

import pytest
from app.vsm import database
from app.vsm.database import get_db
from app.vsm.main import app
from app.vsm.models import Base, Stage, StageTransition, WorkItem, WorkItemType
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

SIX_STAGES = ["Work item", "Commit", "Pull request", "Build", "Deploy to staging", "Promotion to production"]


@pytest.fixture
def session(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    database.init_db()
    db = database.SessionLocal()
    app.dependency_overrides[get_db] = lambda: db
    yield db
    app.dependency_overrides.pop(get_db)
    db.close()


def walk(db, component: str, hours_per_stage: list[float]) -> None:
    """Create an item for a component and move it through all six stages, ending an hour ago."""
    stages = db.query(Stage).order_by(Stage.order).all()
    end = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    start = end - timedelta(hours=sum(hours_per_stage))
    item = WorkItem(title=f"{component} change", type=WorkItemType.FEATURE, component=component, created_at=start)
    db.add(item)
    db.flush()
    at = start
    for stage, hours in zip(stages, [*hours_per_stage, 0]):
        db.add(StageTransition(work_item_id=item.id, to_stage_id=stage.id, timestamp=at))
        at += timedelta(hours=hours)
    db.commit()


def test_default_stages_are_the_specs_six(session) -> None:
    names = [stage["name"] for stage in TestClient(app).get("/api/v1/stages").json()]
    assert names == SIX_STAGES


def test_new_work_item_records_its_component_and_starts_in_the_first_stage(session) -> None:
    body = TestClient(app).post("/api/v1/work-items", json={"title": "t", "type": "task", "component": "svc-a"}).json()
    assert (body["component"], body["current_stage"]) == ("svc-a", "Work item")


def test_metrics_for_one_component_carry_lead_time_and_time_per_stage(session) -> None:
    walk(session, "svc-a", [2, 1, 4, 1, 2])
    walk(session, "svc-b", [10, 10, 10, 10, 10])
    body = TestClient(app).get("/api/v1/metrics", params={"component": "svc-a"}).json()
    assert body["throughput"] == 1
    assert body["lead_time_avg"] == pytest.approx(10.0)
    assert [(s["stage"], s["avg_hours"]) for s in body["stage_times"]] == [
        ("Work item", 2.0),
        ("Commit", 1.0),
        ("Pull request", 4.0),
        ("Build", 1.0),
        ("Deploy to staging", 2.0),
        ("Promotion to production", None),
    ]


def test_metrics_without_a_component_cover_every_item(session) -> None:
    walk(session, "svc-a", [2, 1, 4, 1, 2])
    walk(session, "svc-b", [10, 10, 10, 10, 10])
    body = TestClient(app).get("/api/v1/metrics").json()
    assert (body["throughput"], body["lead_time_avg"]) == (2, pytest.approx(30.0))
