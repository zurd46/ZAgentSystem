"""WorkflowManager – verwaltet Workflow-Lebenszyklus."""

from __future__ import annotations

from datetime import datetime

from loguru import logger

from app.models.enums import WorkflowState
from app.models.schemas import Task, Workflow, WorkflowRequest, WorkflowStatus


class WorkflowManager:
    """Verwaltet die Erstellung, Aktualisierung, Abfrage und Löschung von Workflows."""

    def __init__(self) -> None:
        self._workflows: dict[str, Workflow] = {}

    async def create_workflow(self, request: WorkflowRequest) -> Workflow:
        """Neuen Workflow aus einem Request erstellen."""
        wf = Workflow(
            title=request.title,
            description=request.description,
            metadata={
                "context": request.context,
                "requirements": request.requirements,
                **request.metadata,
            },
        )
        self._workflows[wf.workflow_id] = wf
        logger.info(f"  ✓ Workflow {wf.workflow_id[:8]}...")
        return wf

    async def get_workflow(self, workflow_id: str) -> Workflow | None:
        """Workflow anhand der ID abrufen."""
        return self._workflows.get(workflow_id)

    async def update_workflow_state(
        self, workflow_id: str, state: WorkflowState
    ) -> Workflow | None:
        """State eines Workflows aktualisieren."""
        wf = self._workflows.get(workflow_id)
        if wf:
            wf.state = state
            wf.updated_at = datetime.utcnow()
            if state in (
                WorkflowState.COMPLETED,
                WorkflowState.FAILED,
                WorkflowState.CANCELLED,
            ):
                wf.completed_at = datetime.utcnow()
        return wf

    async def cancel_workflow(self, workflow_id: str) -> Workflow | None:
        """Workflow abbrechen (laufenende Tasks werden auf CANCELLED gesetzt)."""
        wf = self._workflows.get(workflow_id)
        if not wf:
            return None
        wf.state = WorkflowState.CANCELLED
        wf.completed_at = datetime.utcnow()
        wf.updated_at = datetime.utcnow()
        for task in wf.tasks:
            if task.state.name in ("PENDING", "ASSIGNED", "IN_PROGRESS"):
                task.state = task.state.CANCELLED  # type: ignore
        logger.info(f"  ⊘ Workflow {workflow_id[:8]}... cancelled")
        return wf

    async def delete_workflow(self, workflow_id: str) -> bool:
        """Workflow vollständig löschen."""
        if workflow_id in self._workflows:
            del self._workflows[workflow_id]
            logger.info(f"  🗑 Workflow {workflow_id[:8]}... deleted")
            return True
        return False

    async def add_task(self, workflow_id: str, task: Task) -> Workflow | None:
        """Task zu einem Workflow hinzufügen."""
        wf = self._workflows.get(workflow_id)
        if wf:
            wf.tasks.append(task)
            wf.updated_at = datetime.utcnow()
        return wf

    async def update_task(self, workflow_id: str, task: Task) -> Workflow | None:
        """Task in einem Workflow aktualisieren (ersetzt per task_id)."""
        wf = self._workflows.get(workflow_id)
        if wf:
            for i, t in enumerate(wf.tasks):
                if t.task_id == task.task_id:
                    wf.tasks[i] = task
                    break
            wf.updated_at = datetime.utcnow()
        return wf

    async def get_workflow_status(self, workflow_id: str) -> WorkflowStatus | None:
        """Vollständigen Status eines Workflows abrufen."""
        wf = self._workflows.get(workflow_id)
        if not wf:
            return None
        current = next(
            (
                t
                for t in wf.tasks
                if t.state.name in ("PENDING", "ASSIGNED", "IN_PROGRESS")
            ),
            None,
        )
        return WorkflowStatus(
            workflow_id=wf.workflow_id,
            title=wf.title,
            state=wf.state,
            tasks=wf.tasks,
            current_task=current,
            created_at=wf.created_at,
            updated_at=wf.updated_at,
            completed_at=wf.completed_at,
        )

    async def list_workflows(self) -> list[WorkflowStatus]:
        """Alle Workflows mit Status abrufen."""
        return [
            s
            for wid in self._workflows
            if (s := await self.get_workflow_status(wid)) is not None
        ]

    async def reset(self) -> None:
        """Alle Workflows löschen (Admin-Funktion)."""
        count = len(self._workflows)
        self._workflows.clear()
        logger.warning(f"Workflows gelöscht: {count}")


# Prozessweiter Singleton
_workflow_manager_instance: WorkflowManager | None = None


def get_workflow_manager() -> WorkflowManager:
    """Liefert die prozessweit geteilte WorkflowManager-Instanz."""
    global _workflow_manager_instance
    if _workflow_manager_instance is None:
        _workflow_manager_instance = WorkflowManager()
    return _workflow_manager_instance