"""
Self-Healing Process Watchdog Pattern (Portable Architecture Reference)

Monitors critical production daemons on a fixed interval, enforces alert rate-limiting
(cooldowns) to prevent notification storms, writes structured rotating logs, and triggers
idempotent restarts when a required service exits unexpectedly.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ManagedService:
    name: str
    is_alive: Callable[[], bool]
    restart: Callable[[], bool]
    alert_cooldown_sec: int = 300


class WatchdogSupervisor:
    """Deterministic supervisor loop testable with mocked service probes."""

    def __init__(
        self,
        services: list[ManagedService],
        on_alert: Callable[[str], None] | None = None,
    ) -> None:
        self.services = services
        self.on_alert = on_alert
        self._last_alert_ts: dict[str, float] = {}
        self.restart_counts: dict[str, int] = {s.name: 0 for s in services}

    def run_check_cycle(self, now_ts: float | None = None) -> dict[str, str]:
        ts = time.time() if now_ts is None else now_ts
        report: dict[str, str] = {}
        for svc in self.services:
            if svc.is_alive():
                report[svc.name] = "HEALTHY"
                continue
            ok = svc.restart()
            if ok:
                self.restart_counts[svc.name] = self.restart_counts.get(svc.name, 0) + 1
                report[svc.name] = "RESTARTED"
                self._emit_alert(svc, f"[Watchdog] Service '{svc.name}' recovered via auto-restart.", ts)
            else:
                report[svc.name] = "RESTART_FAILED"
                self._emit_alert(svc, f"[Watchdog] CRITICAL: Service '{svc.name}' failed restart!", ts)
        return report

    def _emit_alert(self, svc: ManagedService, msg: str, now_ts: float) -> None:
        if self.on_alert is None:
            return
        last = self._last_alert_ts.get(svc.name, -1e18)
        if (now_ts - last) >= svc.alert_cooldown_sec:
            self._last_alert_ts[svc.name] = now_ts
            self.on_alert(msg)
