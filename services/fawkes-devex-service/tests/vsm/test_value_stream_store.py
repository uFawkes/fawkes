"""Storing each change's path, safely repeated (#3177)."""

from datetime import UTC, datetime, timedelta

import pytest
from app.vsm import database
from app.vsm.collector import __main__ as collector
from app.vsm.collector.sources import Service
from app.vsm.collector.store import store
from app.vsm.collector.value_stream import Path
from app.vsm.database import get_db
from app.vsm.main import app
from app.vsm.models import StageTransition, WorkItem
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

NOW = datetime.now(UTC).replace(microsecond=0)
STAGES = ["Work item", "Commit", "Pull request", "Build", "Deploy to staging", "Promotion to production"]
SERVICE = Service("acme/orders", "registry.example.com/orders")


def path(number: int, stages: int, first: int = 0, title: str = "a change") -> Path:
    """A change in its `stages`-th stage, entering one every 2 hours; the sixth was 2 hours ago."""
    entered = {name: NOW - timedelta(hours=12 - 2 * i) for i, name in enumerate(STAGES[:stages]) if i >= first}
    return Path(number, title, entered)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    database.init_db()
    with database.SessionLocal() as session:
        app.dependency_overrides[get_db] = lambda: session
        yield session
        app.dependency_overrides.pop(get_db)


def metrics(component: str = "orders") -> dict:
    return TestClient(app).get("/api/v1/metrics", params={"component": component}).json()


def test_a_delivered_change_gives_lead_cycle_and_stage_times(db) -> None:
    store(db, SERVICE, [path(1, stages=6)])
    found = metrics()
    assert (found["throughput"], found["wip"]) == (1, 0)
    # Lead time starts at the issue, cycle time at the first commit.
    assert (found["lead_time_avg"], found["cycle_time_avg"]) == (10, 8)
    assert [s["avg_hours"] for s in found["stage_times"]] == [2, 2, 2, 2, 2, None]


def test_without_an_issue_lead_and_cycle_time_are_the_same(db) -> None:
    store(db, SERVICE, [path(1, stages=6, first=1)])
    found = metrics()
    assert (found["lead_time_avg"], found["cycle_time_avg"]) == (8, 8)
    assert found["stage_times"][0]["avg_hours"] is None


def test_storing_the_same_paths_again_changes_nothing(db) -> None:
    for _ in range(2):
        store(db, SERVICE, [path(1, stages=6), path(2, stages=3)])
    assert (db.query(WorkItem).count(), db.query(StageTransition).count()) == (2, 9)


def test_a_change_moves_on_and_takes_its_new_title(db) -> None:
    store(db, SERVICE, [path(1, stages=3)])
    assert metrics()["wip"] == 1
    store(db, SERVICE, [path(1, stages=6, title="renamed")])
    assert (metrics()["wip"], metrics()["throughput"], db.query(WorkItem).one().title) == (0, 1, "renamed")


def test_a_closed_pull_request_leaves_but_delivered_work_stays(db) -> None:
    store(db, SERVICE, [path(1, stages=6), path(2, stages=3)])
    # Argo CD forgets old syncs, so a delivered change disappears from the sources too.
    store(db, SERVICE, [])
    assert [item.external_id for item in db.query(WorkItem)] == ["acme/orders#1"]


def test_other_services_and_hand_made_items_are_left_alone(db) -> None:
    other = Service("acme/billing", "registry.example.com/billing")
    store(db, other, [path(1, stages=3)])
    TestClient(app).post("/api/v1/work-items", json={"title": "by hand", "type": "task", "component": "orders"})
    store(db, SERVICE, [])
    assert db.query(WorkItem).count() == 2


def test_one_failing_service_does_not_stop_the_others_but_fails_the_run(db, monkeypatch, caplog) -> None:
    def read(service, *_):
        if service.name == "broken":
            raise RuntimeError("GitHub is down")
        return [path(1, stages=3)]

    monkeypatch.setattr(collector, "read_paths", read)
    services = [Service("acme/broken", "x"), SERVICE]
    assert collector.collect(services, github=None, kubernetes=None, builds=[]) == 1
    assert metrics()["wip"] == 1
    assert "GitHub is down" in caplog.text


def test_services_are_named_in_the_environment() -> None:
    found = collector.services(
        {"VSM_SERVICES": "acme/orders, acme/billing", "VSM_IMAGE_PREFIX": "registry.example.com"}
    )
    assert found == [SERVICE, Service("acme/billing", "registry.example.com/billing")]


def test_stages_entered_at_the_same_moment_are_read_in_stage_order(db) -> None:
    opened = NOW - timedelta(hours=8)
    shipped = {"Pull request": opened, "Build": NOW - timedelta(hours=5), "Promotion to production": NOW}
    store(db, SERVICE, [Path(1, "t", shipped)])
    store(db, SERVICE, [Path(1, "t", {"Commit": opened, **shipped})])
    hours = {s["stage"]: s["avg_hours"] for s in metrics()["stage_times"]}
    assert (hours["Commit"], hours["Pull request"]) == (0, 3)
