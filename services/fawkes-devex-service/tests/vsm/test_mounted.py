"""VSM runs inside the DevEx service, under /vsm (ADR-039 rule 4, #3177)."""

from app.main import app
from app.vsm import main as vsm
from fastapi.testclient import TestClient


def test_vsm_answers_under_its_prefix_and_only_there() -> None:
    client = TestClient(app)
    assert client.get("/vsm/api/v1/health").json()["service"] == "vsm-service"
    assert client.get("/api/v1/health").status_code == 404


def test_starting_the_service_starts_vsm(monkeypatch) -> None:
    started = []
    monkeypatch.setattr(vsm, "init_db", lambda: started.append("vsm"))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert started == ["vsm"]
