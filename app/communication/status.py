"""Status tracking and reporting for all agents in the workflow."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.models.enums import AgentRole, TaskState
from app.models.schemas import AgentStatus, Task


class StatusTracker:
    """
    Tracks and aggregates status reports from all agents.

    Provides:
    - Per-agent status history
    - Workflow-level status aggregation
    - Dependency resolution tracking
    - Blocked task detection
    """

    def __init__(self) -> None:
        self._status_reports: dict[str, list[AgentStatus]] = {}  # workflow_id -> reports
        self._agent_states: dict[str, dict[str, TaskState]] = {}  # workflow_id -> {agent -> state}

    def record_status(self, status: AgentStatus) -> None:
        """Record a status report from an agent."""
        wf_id = status.workflow_id

        if wf_id not in self._status_reports:
            self._status_reports[wf_id] = []
        self._status_reports[wf_id].append(status)

        if wf_id not in self._agent_states:
            self._agent_states[wf_id] = {}
        self._agent_states[wf_id][status.agent_role.value] = status.state

        logger.info(
            f"Status: {status.agent_role.value} = {status.state.value} "
            f"(workflow={wf_id[:8]}..., task={status.task_id[:8]}...)"
        )

    def get_workflow_status(self, workflow_id: str) -> dict[str, Any]:
        """Get aggregated status for a workflow."""
        reports = self._status_reports.get(workflow_id, [])
        states = self._agent_states.get(workflow_id, {})

        return {
            "workflow_id": workflow_id,
            "total_reports": len(reports),
            "agent_states": states,
            "latest_reports": reports[-10:] if reports else [],
            "completed_agents": [
                agent for agent, state in states.items() if state == TaskState.COMPLETED
            ],
            "failed_agents": [
                agent for agent, state in states.items() if state == TaskState.FAILED
            ],
            "blocked_agents": [
                agent for agent, state in states.items() if state == TaskState.BLOCKED
            ],
            "active_agents": [
                agent
                for agent, state in states.items()
                if state in (TaskState.ASSIGNED, TaskState.IN_PROGRESS)
            ],
        }

    def are_dependencies_met(self, task: Task, workflow_id: str) -> bool:
        """Check if all dependencies for a task are satisfied."""
        states = self._agent_states.get(workflow_id, {})

        for dep_task_id in task.depends_on:
            dep_statuses = [
                s
                for s in self._status_reports.get(workflow_id, [])
                if s.task_id == dep_task_id
            ]
            if not dep_statuses:
                return False
            latest = dep_statuses[-1]
            if latest.state != TaskState.COMPLETED:
                return False

        return True

    def get_blocked_tasks(self, workflow_id: str, tasks: list[Task]) -> list[Task]:
        """Identify tasks that are blocked due to unmet dependencies."""
        blocked = []
        for task in tasks:
            if task.state == TaskState.PENDING and not self.are_dependencies_met(task, workflow_id):
                blocked.append(task)
        return blocked

    def get_agent_reports(
        self,
        workflow_id: str,
        agent_role: AgentRole,
    ) -> list[AgentStatus]:
        """Get all status reports from a specific agent in a workflow."""
        return [
            s
            for s in self._status_reports.get(workflow_id, [])
            if s.agent_role == agent_role
        ]


# Global singleton
status_tracker = StatusTracker()


def get_status_tracker() -> StatusTracker:
    """Get the global status tracker instance."""
    return status_tracker