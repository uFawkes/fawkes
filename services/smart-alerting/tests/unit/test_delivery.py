"""Alert records expire, and a sender hears about alerts that were not processed."""

import json
from datetime import UTC, datetime

import fakeredis
import fakeredis.aioredis
import httpx
import pytest
from app import main
from app.correlation import AlertCorrelator


class Suppressor:
    def __init__(self) -> None:
        self.reason: str | None = None

    async def should_suppress(self, group: dict) -> tuple[bool, str | None]:
        return self.reason is not None, self.reason


class Router:
    def __init__(self) -> None:
        self.sent: list[list[str]] = []
        self.channels = ["mattermost"]

    async def route_alert_group(self, group: dict) -> list[str]:
        self.sent.append([a["fingerprint"] for a in group["alerts"]])
        return self.channels


def alert(fingerprint: str, status: str = "firing") -> main.Alert:
    labels = {"service": "checkout", "alertname": "HighLatency", "severity": "warning"}
    return main.Alert(labels=labels, fingerprint=fingerprint, status=status, startsAt=datetime.now(UTC))


@pytest.fixture
def redis_server() -> fakeredis.FakeServer:
    return fakeredis.FakeServer()


def client(server: fakeredis.FakeServer) -> fakeredis.aioredis.FakeRedis:
    return fakeredis.aioredis.FakeRedis(server=server, decode_responses=True)


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch, redis_server: fakeredis.FakeServer) -> tuple[Suppressor, Router]:
    redis, suppressor, router = client(redis_server), Suppressor(), Router()
    monkeypatch.setattr(main, "redis_client", redis)
    monkeypatch.setattr(main, "correlator", AlertCorrelator(redis))
    monkeypatch.setattr(main, "suppression_engine", suppressor)
    monkeypatch.setattr(main, "router", router)
    return suppressor, router


async def test_alert_records_expire_and_an_update_keeps_the_expiry(wired: tuple[Suppressor, Router]) -> None:
    one = alert("a")
    await main.process_alerts([one], "generic")
    assert 0 < await main.redis_client.ttl(f"alert:{one.id}") <= main.ALERT_RETENTION_SECONDS

    await main.acknowledge_alert(one.id)

    assert await main.redis_client.ttl(f"alert:{one.id}") > 0
    assert json.loads(await main.redis_client.get(f"alert:{one.id}"))["acknowledged"] is True


async def test_a_processing_failure_is_reported_to_the_sender_and_can_be_retried(
    wired: tuple[Suppressor, Router], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, router = wired
    monkeypatch.setattr(main, "ALERTING_API_TOKEN", "t")
    deliver = router.route_alert_group

    async def broken(group: dict) -> list[str]:
        raise ConnectionError("backstage down")

    router.route_alert_group = broken
    body = [alert("a").model_dump(mode="json")]
    headers = {"Authorization": "Bearer t"}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test") as http:
        assert (await http.post("/api/v1/alerts/generic", json=body, headers=headers)).status_code == 503
        router.route_alert_group = deliver
        assert (await http.post("/api/v1/alerts/generic", json=body, headers=headers)).status_code == 200

    assert router.sent == [["a"]]
