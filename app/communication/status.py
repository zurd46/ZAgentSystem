"""Status-Tracking für alle Agenten im Workflow."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.models.enums import AgentRole, TaskState
from app.models.schemas import AgentStatus, Task


class StatusTracker:
    """
    Trackt und aggregiert Statusmeldungen aller Agenten.

    Bietet:
    - Pro-Agent Status-Historie
    - Workflow-weite Status-Aggregation
    - Abhängigkeitsprüfung
    - Blockaden-Erkennung
    """

    def __init__(self) -> None:
        self._status_reports: dict[str, list[AgentStatus]] = {}
        self._agent_states: dict[str, dict[str, TaskState]] = {}

    def record_status(self, status: AgentStatus) -> None:
        """Statusbericht eines Agenten aufzeichnen."""
        wf_id = status.workflow_id

        if wf_id not in self._status_reports:
            self._status_reports[wf_id] = []
        self._status_reports[wf_id].append(status)

        if wf_id not in self._agent_states:
            self._agent_states[wf_id] = {}
        self._agent_states[wf_id][status.agent_role.value] = status.state

    def get_workflow_status(self, workflow_id: str) -> dict[str, Any]:
        """Aggregierten Status für einen Workflow abrufen."""
        reports = self._status_reports.get(workflow_id, [])
        states = self._agent_states.get(workflow_id, {})

        return {
            "workflow_id": workflow_id,
            "total_reports": len(reports),
            "agent_states": states,
            "latest_reports": [r.model_dump() for r in reports[-10:]],
            "completed_agents": [
                a for a, s in states.items() if s == TaskState.COMPLETED
            ],
            "failed_agents": [
                a for a, s in states.items() if s == TaskState.FAILED
            ],
            "blocked_agents": [
                a for a, s in states.items() if s == TaskState.BLOCKED
            ],
            "active_agents": [
                a
                for a, s in states.items()
                if s in (TaskState.ASSIGNED, TaskState.IN_PROGRESS)
            ],
        }

    def are_dependencies_met(self, task: Task, workflow_id: str) -> bool:
        """Prüft, ob alle Abhängigkeiten eines Tasks erfüllt sind."""
        for dep_task_id in task.depends_on:
            dep_statuses = [
                s
                for s in self._status_reports.get(workflow_id, [])
                if s.task_id == dep_task_id
            ]
            if not dep_statuses:
                return False
            if dep_statuses[-1].state != TaskState.COMPLETED:
                return False
        return True

    def get_blocked_tasks(self, workflow_id: str, tasks: list[Task]) -> list[Task]:
        """Blockierte Tasks identifizieren."""
        return [
            t
            for t in tasks
            if t.state == TaskState.PENDING and not self.are_dependencies_met(t, workflow_id)
        ]


# Globaler Singleton
_status_tracker_instance: StatusTracker | None = None


def get_status_tracker() -> StatusTracker:
    """Globalen StatusTracker abrufen."""
    global _status_tracker_instance
    if _status_tracker_instance is None:
        _status_tracker_instance = StatusTracker()
    return _status_tracker_instance