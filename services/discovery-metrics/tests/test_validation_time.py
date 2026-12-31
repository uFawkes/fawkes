"""time_to_validation_days follows validated_date, including when it is removed."""

from collections.abc import Iterator

import pytest
from app.database import get_db
from app.main import app
from app.models import Base
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    app.dependency_overrides[get_db] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db)
    session.close()


def test_removing_the_validation_date_clears_the_days(client: TestClient) -> None:
    body = {"title": "t", "description": "d", "source": "s", "category": "c", "priority": "high", "status": "draft"}
    created = client.post("/api/v1/insights", json=body).json()
    url = f"/api/v1/insights/{created['id']}"

    validated = client.put(url, json={"validated_date": "2099-01-01T00:00:00Z"})
    assert validated.status_code == 200, validated.text
    assert validated.json()["time_to_validation_days"] > 0

    assert client.put(url, json={"status": "validated"}).json()["time_to_validation_days"] > 0
    assert client.put(url, json={"validated_date": None}).json()["time_to_validation_days"] is None
