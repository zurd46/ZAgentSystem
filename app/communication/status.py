"""Status-Tracking für alle Agenten im Workflow."""

from __future__ import annotations

from typing import Any

from app.models.enums import TaskState
from app.models.schemas import AgentStatus, Task


class StatusTracker:
    """Trackt und aggregiert Statusmeldungen aller Agenten."""

    def __init__(self) -> None:
        self._reports: dict[str, list[AgentStatus]] = {}
        self._states: dict[str, dict[str, TaskState]] = {}

    def record_status(self, status: AgentStatus) -> None:
        """Statusbericht eines Agenten aufzeichnen."""
        wid = status.workflow_id
        self._reports.setdefault(wid, []).append(status)
        self._states.setdefault(wid, {})[status.agent_role.value] = status.state

    def get_workflow_status(self, workflow_id: str) -> dict[str, Any]:
        """Aggregierten Status für einen Workflow abrufen."""
        reports = self._reports.get(workflow_id, [])
        states = self._states.get(workflow_id, {})
        return {
            "workflow_id": workflow_id,
            "total_reports": len(reports),
            "agent_states": {k: v.value for k, v in states.items()},
            "completed": [
                a for a, s in states.items() if s == TaskState.COMPLETED
            ],
            "failed": [a for a, s in states.items() if s == TaskState.FAILED],
            "active": [
                a
                for a, s in states.items()
                if s in (TaskState.ASSIGNED, TaskState.IN_PROGRESS)
            ],
            "latest_reports": [r.model_dump() for r in reports[-10:]],
        }

    def are_dependencies_met(self, task: Task, workflow_id: str) -> bool:
        """Prüft, ob alle Abhängigkeiten eines Tasks erfüllt sind."""
        for dep in task.depends_on:
            deps = [
                s for s in self._reports.get(workflow_id, []) if s.task_id == dep
            ]
            if not deps or deps[-1].state != TaskState.COMPLETED:
                return False
        return True

    def reset(self) -> None:
        """Alle Status-Reports löschen (Admin-Funktion)."""
        count = sum(len(v) for v in self._reports.values())
        self._reports.clear()
        self._states.clear()


_tracker_instance: StatusTracker | None = None


def get_status_tracker() -> StatusTracker:
    """Globalen StatusTracker abrufen (Singleton)."""
    global _tracker_instance
    if _tracker_instance is None:
        _tracker_instance = StatusTracker()
    return _tracker_instance