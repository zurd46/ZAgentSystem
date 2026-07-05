"""Status-Tracking für alle Agenten."""

from __future__ import annotations

from typing import Any

from app.models.enums import AgentRole, TaskState
from app.models.schemas import AgentStatus, Task


class StatusTracker:
    def __init__(self) -> None:
        self._reports: dict[str, list[AgentStatus]] = {}
        self._states: dict[str, dict[str, TaskState]] = {}

    def record_status(self, status: AgentStatus) -> None:
        wid = status.workflow_id
        self._reports.setdefault(wid, []).append(status)
        self._states.setdefault(wid, {})[status.agent_role.value] = status.state

    def get_workflow_status(self, workflow_id: str) -> dict[str, Any]:
        reports = self._reports.get(workflow_id, [])
        states = self._states.get(workflow_id, {})
        return {
            "workflow_id": workflow_id,
            "total_reports": len(reports),
            "agent_states": states,
            "completed": [a for a, s in states.items() if s == TaskState.COMPLETED],
            "failed": [a for a, s in states.items() if s == TaskState.FAILED],
            "active": [a for a, s in states.items() if s in (TaskState.ASSIGNED, TaskState.IN_PROGRESS)],
        }

    def are_dependencies_met(self, task: Task, workflow_id: str) -> bool:
        for dep in task.depends_on:
            deps = [s for s in self._reports.get(workflow_id, []) if s.task_id == dep]
            if not deps or deps[-1].state != TaskState.COMPLETED:
                return False
        return True


_tracker_instance: StatusTracker | None = None

def get_status_tracker() -> StatusTracker:
    global _tracker_instance
    if _tracker_instance is None:
        _tracker_instance = StatusTracker()
    return _tracker_instance