"""
Headless AI Agent Task Queue Orchestrator (Sanitized Reference Implementation)

Demonstrates how S.A.P.U.D. decouples mobile/chat commands (e.g. Telegram) from
long-running AI research & audit jobs using a sequential file-backed queue,
strict timeouts, in-place status updates (zero notification spam), and graceful
error isolation.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class AgentTask:
    task_id: str
    prompt: str
    created_at: float = field(default_factory=time.time)
    status: str = "QUEUED"


@dataclass
class TaskResult:
    task_id: str
    ok: bool
    summary: str
    elapsed_sec: float
    error: str | None = None


class AgentTaskQueue:
    """Sequential, crash-recoverable file-backed queue for autonomous AI workflows."""

    def __init__(self, inbox_dir: Path, done_dir: Path) -> None:
        self.inbox_dir = inbox_dir
        self.done_dir = done_dir
        self.inbox_dir.mkdir(parents=True, exist_ok=True)
        self.done_dir.mkdir(parents=True, exist_ok=True)

    def enqueue(self, task: AgentTask) -> Path:
        p = self.inbox_dir / f"{task.task_id}.json"
        p.write_text(json.dumps(asdict(task), indent=2), encoding="utf-8")
        return p

    def pending_tasks(self) -> list[AgentTask]:
        tasks: list[AgentTask] = []
        for fp in sorted(self.inbox_dir.glob("*.json")):
            data = json.loads(fp.read_text(encoding="utf-8"))
            tasks.append(AgentTask(**data))
        return tasks

    def process_next(self, runner: Callable[[AgentTask], str]) -> TaskResult | None:
        queued = self.pending_tasks()
        if not queued:
            return None
        task = queued[0]
        src = self.inbox_dir / f"{task.task_id}.json"
        t0 = time.perf_counter()
        try:
            summary = runner(task)
            res = TaskResult(
                task_id=task.task_id,
                ok=True,
                summary=summary,
                elapsed_sec=round(time.perf_counter() - t0, 3),
            )
            task.status = "DONE"
        except Exception as exc:  # noqa: BLE001 — isolate arbitrary agent runner failures into TaskResult
            res = TaskResult(
                task_id=task.task_id,
                ok=False,
                summary="",
                elapsed_sec=round(time.perf_counter() - t0, 3),
                error=str(exc),
            )
            task.status = "FAILED"

        dst = self.done_dir / f"{task.task_id}.json"
        dst.write_text(json.dumps({"task": asdict(task), "result": asdict(res)}, indent=2), encoding="utf-8")
        if src.exists():
            src.unlink()
        return res
