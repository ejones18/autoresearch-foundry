"""Shared state between the HTTP handler and background research worker."""

import asyncio
from dataclasses import dataclass, field
from enum import Enum


class WorkerStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"


@dataclass
class Experiment:
    branch: str
    description: str
    job_name: str | None = None
    status: str = "pending"  # pending | running | completed | failed
    val_accuracy: float | None = None
    train_accuracy: float | None = None
    training_seconds: float | None = None
    accepted: bool | None = None  # True=merged, False=rejected, None=pending


@dataclass
class SharedState:
    """Thread-safe shared state between handler and worker."""

    status: WorkerStatus = WorkerStatus.IDLE
    current_step: str = ""
    experiments: list[Experiment] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    goal: str = ""
    error: str | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    _stop_event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)

    def log(self, msg: str):
        self.logs.append(msg)

    @property
    def best_experiment(self) -> Experiment | None:
        completed = [e for e in self.experiments if e.val_accuracy is not None]
        if not completed:
            return None
        return max(completed, key=lambda e: e.val_accuracy)

    def summary(self) -> str:
        """Produce a human-readable status summary."""
        lines = [f"**Status:** {self.status.value}"]
        if self.goal:
            lines.append(f"**Goal:** {self.goal}")
        if self.current_step:
            lines.append(f"**Current step:** {self.current_step}")
        if self.error:
            lines.append(f"**Error:** {self.error}")

        if self.experiments:
            lines.append(f"\n**Experiments ({len(self.experiments)}):**")
            for i, exp in enumerate(self.experiments, 1):
                acc = f"val_accuracy={exp.val_accuracy:.4f}" if exp.val_accuracy else f"status={exp.status}"
                disposition = ""
                if exp.accepted is True:
                    disposition = " ✓ merged"
                elif exp.accepted is False:
                    disposition = " ✗ rejected"
                lines.append(f"  {i}. `{exp.branch}` — {exp.description} [{acc}]{disposition}")

        best = self.best_experiment
        if best:
            lines.append(f"\n**Best so far:** `{best.branch}` with val_accuracy={best.val_accuracy:.4f}")

        if self.logs:
            recent = self.logs[-5:]
            lines.append(f"\n**Recent activity:**")
            for log in recent:
                lines.append(f"  • {log}")

        return "\n".join(lines)

    def reset(self):
        """Reset state for a new research session."""
        self.status = WorkerStatus.IDLE
        self.current_step = ""
        self.experiments = []
        self.logs = []
        self.goal = ""
        self.error = None
        self._stop_event.clear()
