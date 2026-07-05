"""WorkflowManager – verwaltet den Lifecycle einzelner Workflows."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from loguru import logger

from app.models.enums import WorkflowState
from app.models.schemas import Task, Workflow, WorkflowRequest, WorkflowStatus


class WorkflowManager:
    """Verwaltet die Erstellung, Aktualisierung und Abfrage von Workflows."""

    def __init__(self) -> None:
        self._workflows: dict[str, Workflow] = {}

    async def create_workflow(self, request: WorkflowRequest) -> Workflow:
        """Neuen Workflow aus einem Request erstellen."""
        workflow = Workflow(
            title=request.title,
            description=request.description,
            metadata={
                "context": request.context,
                "requirements": request.requirements,
                **request.metadata,
            },
        )
        self._workflows[workflow.workflow_id] = workflow
        logger.info(f"  ✓ Workflow erstellt: {workflow.workflow_id[:8]}... '{workflow.title}'")
        return workflow

    async def get_workflow(self, workflow_id: str) -> Workflow | None:
        """Workflow anhand der ID abrufen."""
        return self._workflows.get(workflow_id)

    async def update_workflow_state(
        self, workflow_id: str, state: WorkflowState
    ) -> Workflow | None:
        """State eines Workflows aktualisieren."""
        workflow = self._workflows.get(workflow_id)
        if workflow:
            workflow.state = state
            workflow.updated_at = datetime.utcnow()
            if state in (
                WorkflowState.COMPLETED,
                WorkflowState.FAILED,
                WorkflowState.CANCELLED,
            ):
                workflow.completed_at = datetime.utcnow()
            logger.debug(f"  Workflow {workflow_id[:8]}... -> {state.value}")
        return workflow

    async def add_task(self, workflow_id: str, task: Task) -> Workflow | None:
        """Task zu einem Workflow hinzufügen."""
        workflow = self._workflows.get(workflow_id)
        if workflow:
            workflow.tasks.append(task)
            workflow.updated_at = datetime.utcnow()
        return workflow

    async def update_task(self, workflow_id: str, task: Task) -> Workflow | None:
        """Task in einem Workflow aktualisieren (ersetzt per task_id)."""
        workflow = self._workflows.get(workflow_id)
        if workflow:
            for i, t in enumerate(workflow.tasks):
                if t.task_id == task.task_id:
                    workflow.tasks[i] = task
                    break
            workflow.updated_at = datetime.utcnow()
        return workflow

    async def get_workflow_status(self, workflow_id: str) -> WorkflowStatus | None:
        """Vollständigen Status eines Workflows abrufen."""
        workflow = self._workflows.get(workflow_id)
        if not workflow:
            return None

        # Aktuellen Task finden
        current_task = None
        for task in workflow.tasks:
            if task.state.name in ("PENDING", "ASSIGNED", "IN_PROGRESS"):
                current_task = task
                break

        return WorkflowStatus(
            workflow_id=workflow.workflow_id,
            title=workflow.title,
            state=workflow.state,
            tasks=workflow.tasks,
            current_task=current_task,
            created_at=workflow.created_at,
            updated_at=workflow.updated_at,
            completed_at=workflow.completed_at,
        )

    async def list_workflows(self) -> list[WorkflowStatus]:
        """Alle Workflows mit Status abrufen."""
        statuses = []
        for wf_id in self._workflows:
            status = await self.get_workflow_status(wf_id)
            if status:
                statuses.append(status)
        return statuses

    async def reset(self) -> None:
        """Alle Workflows löschen (Admin-Funktion)."""
        count = len(self._workflows)
        self._workflows.clear()
        logger.warning(f"Alle {count} Workflows gelöscht")