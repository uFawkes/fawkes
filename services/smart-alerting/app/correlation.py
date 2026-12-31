"""
Alert correlation engine for grouping related alerts.

Groups alerts by:
- Time proximity (within correlation window)
- Service (same service label)
- Symptom (similar alert patterns)
"""

import hashlib
import json
import logging
import os
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import redis.asyncio as redis
from redis.exceptions import WatchError

logger = logging.getLogger(__name__)

# Configuration
CORRELATION_TIME_WINDOW = int(os.getenv("CORRELATION_TIME_WINDOW", "300"))  # 5 minutes
# How long one request owns an alert it is sending, so a second replica does not send it too.
CLAIM_SECONDS = 60
MAX_WRITE_ATTEMPTS = 10


class AlertCorrelator:
    """Correlates and groups related alerts."""

    def __init__(self, redis_client: redis.Redis):
        """Initialize correlator with Redis client."""
        self.redis = redis_client
        self.time_window = timedelta(seconds=CORRELATION_TIME_WINDOW)

    async def correlate_alerts(self, alerts: list[Any]) -> list[dict]:
        """
        Correlate incoming alerts and group related ones.

        Returns list of alert groups.
        """
        groups: list[dict[str, Any]] = []

        # Convert alerts to dict if needed (callers pass Alert models or dicts).
        alert_dicts: list[dict[str, Any]] = []
        for alert in alerts:
            if hasattr(alert, "model_dump"):
                alert_dicts.append(alert.model_dump(mode="json"))  # JSON-safe: groups are stored in Redis
            else:
                alert_dicts.append(alert)

        # Group by correlation key
        correlation_map = defaultdict(list)

        for alert in alert_dicts:
            key = self._generate_grouping_key(alert)
            correlation_map[key].append(alert)

        for grouping_key, grouped_alerts in correlation_map.items():
            pending: list[dict] = []

            def merge(group: dict | None, incoming=grouped_alerts, key=grouping_key, claimed=pending) -> dict:
                return self._merge(group, key, incoming, claimed)

            group = await self._update_group(self._generate_group_id(grouping_key), merge)
            # "pending" is for the caller only: it is never stored.
            groups.append({**group, "pending": pending})

        return groups

    def _merge(self, group: dict | None, grouping_key: str, incoming: list[dict], claimed: list[dict]) -> dict:
        """Add incoming alerts to the group and claim the ones that still need sending."""
        now = datetime.now(timezone.utc)
        if not group or now - datetime.fromisoformat(group["last_seen"]) >= self.time_window:
            group = {
                "id": self._generate_group_id(grouping_key),
                "alerts": [],
                "grouping_key": grouping_key,
                "first_seen": now.isoformat(),
                "suppressed": False,
                "suppression_reason": None,
                "routed_to": None,
            }

        alerts = {self._fingerprint(alert): alert for alert in self._deduplicate_alerts(group["alerts"])}
        for alert in incoming:
            fingerprint = self._fingerprint(alert)
            known = alerts.get(fingerprint)
            # The latest copy wins. Delivery state carries over until the status changes.
            state = {}
            if known and known.get("status") == alert.get("status"):
                state = {k: known[k] for k in ("notified", "claimed_until") if k in known}
            alerts[fingerprint] = {**alert, **state}

        claimed.clear()  # a retried transaction starts again
        for fingerprint in dict.fromkeys(self._fingerprint(alert) for alert in incoming):
            alert = alerts[fingerprint]
            if not alert.get("notified") and alert.get("claimed_until", 0) <= now.timestamp():
                alert["claimed_until"] = now.timestamp() + CLAIM_SECONDS
                claimed.append(alert)

        group["alerts"] = list(alerts.values())
        group["count"] = len(group["alerts"])
        group["last_seen"] = now.isoformat()
        group["priority_score"] = self._calculate_priority(group["alerts"])
        return group

    async def record_outcome(
        self,
        group_id: str,
        sent: list[dict],
        suppressed: bool,
        reason: str | None,
        channels: list[str],
    ) -> None:
        """Save what happened to claimed alerts. Alerts no channel accepted are released for a retry."""
        fingerprints = {self._fingerprint(alert) for alert in sent}

        def apply(group: dict | None) -> dict | None:
            if not group:
                return None
            group["suppressed"], group["suppression_reason"] = suppressed, reason
            if channels:
                group["routed_to"] = sorted(set(group["routed_to"] or []) | set(channels))
            for alert in group["alerts"]:
                if self._fingerprint(alert) in fingerprints:
                    alert.pop("claimed_until", None)
                    if channels:
                        alert["notified"] = True
            return group

        await self._update_group(group_id, apply)

    def _generate_grouping_key(self, alert: dict) -> str:
        """
        Generate grouping key based on alert attributes.

        Groups by: service, alertname, severity
        """
        labels = alert.get("labels", {})

        service = labels.get("service", "unknown")
        alertname = labels.get("alertname", "unknown")
        severity = labels.get("severity", "medium")

        # Create a grouping key
        key = f"{service}:{alertname}:{severity}"
        return key

    def _generate_group_id(self, grouping_key: str) -> str:
        """Generate unique group ID from grouping key."""
        hash_obj = hashlib.md5(grouping_key.encode(), usedforsecurity=False)
        return f"group-{hash_obj.hexdigest()[:8]}"

    def _calculate_priority(self, alerts: list[dict]) -> float:
        """
        Calculate priority score for alert group.

        Formula: severity_score × impact_score × frequency_score
        Range: 0.0 to 100.0
        """
        if not alerts:
            return 0.0

        # Severity scoring
        severity_map = {"critical": 10.0, "high": 7.5, "warning": 5.0, "medium": 5.0, "low": 2.5, "info": 1.0}

        max_severity = 0.0
        for alert in alerts:
            severity = alert.get("labels", {}).get("severity", "medium")
            score = severity_map.get(severity, 5.0)
            max_severity = max(max_severity, score)

        # Impact scoring (based on number of affected services/pods)
        affected_services = set()
        affected_pods = set()

        for alert in alerts:
            labels = alert.get("labels", {})
            if "service" in labels:
                affected_services.add(labels["service"])
            if "pod" in labels:
                affected_pods.add(labels["pod"])

        impact_score = min(len(affected_services) + len(affected_pods) * 0.5, 10.0)

        # Frequency scoring (based on alert count)
        frequency_score = min(len(alerts) * 0.5, 10.0)

        # Combined priority score
        priority = (max_severity * 0.5) + (impact_score * 0.3) + (frequency_score * 0.2)

        return round(priority, 2)

    def _fingerprint(self, alert: dict) -> str:
        """Identity of an alert: its fingerprint, or a hash of its labels."""
        if alert.get("fingerprint"):
            return alert["fingerprint"]
        labels = json.dumps(alert.get("labels", {}), sort_keys=True)
        return hashlib.md5(labels.encode(), usedforsecurity=False).hexdigest()

    def _deduplicate_alerts(self, alerts: list[dict]) -> list[dict]:
        """Remove duplicate alerts based on fingerprint or labels."""
        seen_fingerprints = set()
        deduplicated = []

        for alert in alerts:
            fingerprint = self._fingerprint(alert)

            if fingerprint not in seen_fingerprints:
                seen_fingerprints.add(fingerprint)
                deduplicated.append(alert)

        return deduplicated

    async def _update_group(self, group_id: str, change: Callable[[dict | None], dict | None]) -> dict:
        """Read, change and save one group atomically, retrying when another writer got there first."""
        key = f"alert_group:{group_id}"
        expiration = int(self.time_window.total_seconds() * 2)  # keep history past the window

        for _ in range(MAX_WRITE_ATTEMPTS):
            async with self.redis.pipeline(transaction=True) as pipe:
                try:
                    await pipe.watch(key)
                    raw = await pipe.get(key)
                    group = change(json.loads(raw) if raw else None)
                    if group is None:  # expired: nothing left to update
                        return {}
                    pipe.multi()
                    pipe.setex(key, expiration, json.dumps(group))
                    pipe.lrem("alert_groups:recent", 0, group_id)
                    pipe.lpush("alert_groups:recent", group_id)
                    pipe.ltrim("alert_groups:recent", 0, 99)  # Keep last 100
                    await pipe.execute()
                    return group
                except WatchError:
                    continue
        raise RuntimeError(f"Alert group {group_id} kept changing, gave up after {MAX_WRITE_ATTEMPTS} attempts")

    async def get_recent_groups(self, limit: int = 50) -> list[dict]:
        """Get recent alert groups."""
        raw_ids = await self.redis.lrange("alert_groups:recent", 0, limit - 1)
        # redis-py types these as bytes; the keys below are str f-strings.
        group_ids = [g.decode() if isinstance(g, bytes) else g for g in raw_ids]

        groups: list[dict] = []
        for group_id in group_ids:
            group_data = await self.redis.get(f"alert_group:{group_id}")
            if group_data:
                groups.append(json.loads(group_data))

        return groups

    async def get_group(self, group_id: str) -> dict | None:
        """Get specific alert group."""
        group_data = await self.redis.get(f"alert_group:{group_id}")

        if group_data:
            return json.loads(group_data)

        return None
