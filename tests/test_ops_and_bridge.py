"""Offline unit tests for WatchdogSupervisor, Macro/VIX Alert Classifier, and AgentTaskQueue."""
from __future__ import annotations

from pathlib import Path

from agent_bridge import AgentTask, AgentTaskQueue
from ops_supervisor import compute_alert_state
from ops_supervisor.watchdog_blueprint import ManagedService, WatchdogSupervisor


def test_watchdog_auto_restart_and_alert_cooldown() -> None:
    state = {"alive": False}
    alerts: list[str] = []

    svc = ManagedService(
        name="live_bot",
        is_alive=lambda: state["alive"],
        restart=lambda: True,
        alert_cooldown_sec=300,
    )
    wd = WatchdogSupervisor([svc], on_alert=alerts.append)

    r1 = wd.run_check_cycle(now_ts=1000.0)
    assert r1["live_bot"] == "RESTARTED"
    assert len(alerts) == 1

    # Second failure 60s later restarts service but suppresses duplicate alert within 300s cooldown
    r2 = wd.run_check_cycle(now_ts=1060.0)
    assert r2["live_bot"] == "RESTARTED"
    assert len(alerts) == 1
    assert wd.restart_counts["live_bot"] == 2

    # Healthy once recovered
    state["alive"] = True
    r3 = wd.run_check_cycle(now_ts=1400.0)
    assert r3["live_bot"] == "HEALTHY"


def test_macro_vix_alert_classifier() -> None:
    red = compute_alert_state(24.5, [{"title": "Core PPI m/m", "is_red": True, "mins_away": 15}])
    assert red["alert_level"] == "RED"
    assert red["in_red_window_30m"] is True

    elev = compute_alert_state(24.6, [{"title": "Core PPI m/m", "is_red": True, "mins_away": 300}])
    assert elev["alert_level"] == "ELEVATED"
    assert elev["in_red_window_30m"] is False

    calm = compute_alert_state(15.2, [])
    assert calm["alert_level"] == "GREEN"


def test_agent_task_queue_success_and_error_isolation(tmp_path: Path) -> None:
    q = AgentTaskQueue(tmp_path / "inbox", tmp_path / "done")
    q.enqueue(AgentTask(task_id="001_audit", prompt="Run 5-iteration tournament"))
    q.enqueue(AgentTask(task_id="002_fail", prompt="Trigger simulated crash"))

    r1 = q.process_next(lambda t: f"Completed {t.task_id}")
    assert r1 is not None and r1.ok is True
    assert (tmp_path / "done" / "001_audit.json").exists()

    def _boom(_: AgentTask) -> str:
        raise RuntimeError("Simulated CLI timeout")

    r2 = q.process_next(_boom)
    assert r2 is not None and r2.ok is False
    assert "Simulated CLI timeout" in (r2.error or "")
    assert q.pending_tasks() == []
