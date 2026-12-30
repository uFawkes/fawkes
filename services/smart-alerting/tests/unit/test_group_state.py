"""Alert groups survive concurrent writers and repeat batches."""

from datetime import UTC, datetime

import fakeredis
import fakeredis.aioredis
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


async def stored_group() -> dict:
    (group,) = await main.correlator.get_recent_groups()
    return group


async def test_a_concurrent_write_to_the_same_group_is_not_lost(redis_server: fakeredis.FakeServer) -> None:
    """A second replica writes between the first one's read and its write."""
    redis, other = client(redis_server), AlertCorrelator(client(redis_server))
    make_pipeline = redis.pipeline
    interfered = False

    def pipeline(*args, **kwargs):
        pipe = make_pipeline(*args, **kwargs)
        execute = pipe.execute

        async def interfering_execute(*a, **k):
            nonlocal interfered
            if not interfered:
                interfered = True
                await other.correlate_alerts([alert("b")])
            return await execute(*a, **k)

        pipe.execute = interfering_execute
        return pipe

    redis.pipeline = pipeline
    correlator = AlertCorrelator(redis)

    await correlator.correlate_alerts([alert("a")])

    (group,) = await correlator.get_recent_groups()
    assert sorted(a["fingerprint"] for a in group["alerts"]) == ["a", "b"]
    assert group["count"] == 2


async def test_duplicates_are_removed_before_the_group_is_saved(wired: tuple[Suppressor, Router]) -> None:
    await main.process_alerts([alert("a"), alert("a")], "generic")
    await main.process_alerts([alert("a")], "generic")

    group = await stored_group()
    assert group["count"] == 1
    assert len(group["alerts"]) == 1


async def test_the_routing_result_is_saved_and_only_new_alerts_are_sent(wired: tuple[Suppressor, Router]) -> None:
    _, router = wired
    await main.process_alerts([alert("a")], "generic")
    await main.process_alerts([alert("a"), alert("b")], "generic")
    await main.process_alerts([alert("b")], "generic")

    assert router.sent == [["a"], ["b"]]
    assert (await stored_group())["routed_to"] == ["mattermost"]


async def test_a_change_of_status_is_sent_again(wired: tuple[Suppressor, Router]) -> None:
    _, router = wired
    await main.process_alerts([alert("a")], "generic")
    await main.process_alerts([alert("a", status="resolved")], "generic")

    assert router.sent == [["a"], ["a"]]


async def test_suppression_is_saved_and_the_alert_is_sent_once_it_lifts(wired: tuple[Suppressor, Router]) -> None:
    suppressor, router = wired
    suppressor.reason = "maintenance"
    await main.process_alerts([alert("a")], "generic")

    group = await stored_group()
    assert (group["suppressed"], group["suppression_reason"]) == (True, "maintenance")
    suppressor.reason = None
    await main.process_alerts([alert("a")], "generic")
    assert router.sent == [["a"]]


async def test_an_alert_no_channel_accepted_is_tried_again(wired: tuple[Suppressor, Router]) -> None:
    _, router = wired
    router.channels = []
    await main.process_alerts([alert("a")], "generic")
    router.channels = ["mattermost"]
    await main.process_alerts([alert("a")], "generic")

    assert router.sent == [["a"], ["a"]]
