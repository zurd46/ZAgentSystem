"""WorkflowManager – verwaltet den Workflow-Lebenszyklus.

Write-through-Cache: hält Workflows in-memory und persistiert jede Änderung
best-effort in die DB (``workflows``-Tabelle). Ohne erreichbare DB arbeitet er
rein in-memory weiter (degraded), verliert dann aber den Zustand beim Neustart.
"""

from __future__ import annotations

from datetime import datetime

from loguru import logger

from app.config import settings
from app.db.workflow_repository import get_workflow_repository
from app.models.enums import TaskState, WorkflowState
from app.models.schemas import Task, Workflow, WorkflowRequest, WorkflowStatus

# Nicht-terminale Workflow-Zustände: laufen noch oder warten.
_NON_TERMINAL_WF = (
    WorkflowState.CREATED,
    WorkflowState.PLANNING,
    WorkflowState.IN_PROGRESS,
    WorkflowState.WAITING_FOR_AGENTS,
)
# Offene Task-Zustände, die bei einem Abbruch als fehlgeschlagen gelten.
_OPEN_TASK_STATES = (
    TaskState.PENDING,
    TaskState.ASSIGNED,
    TaskState.IN_PROGRESS,
    TaskState.REVIEWING,
)


class WorkflowManager:
    def __init__(self) -> None:
        self._workflows: dict[str, Workflow] = {}
        self._repo = get_workflow_repository()
        self._loaded = False

    @property
    def _cross_process(self) -> bool:
        """Im Queue-Backend laufen Web- und Worker-Prozess getrennt; dann ist
        Postgres die Quelle der Wahrheit und Reads dürfen nicht aus einem
        veralteten In-Memory-Cache kommen."""
        return (settings.workflow_backend or "").strip().lower() == "queue"

    async def _ensure_loaded(self) -> None:
        """Einmalig persistierte Workflows in den Cache laden (best-effort)."""
        if self._loaded:
            return
        self._loaded = True
        for data in await self._repo.all():
            try:
                wf = Workflow.model_validate(data)
                self._workflows[wf.workflow_id] = wf
            except Exception as exc:  # beschädigter Datensatz -> überspringen
                logger.warning(f"Persistierter Workflow nicht ladbar: {exc}")
        if self._workflows:
            logger.info(f"  ✓ {len(self._workflows)} Workflow(s) aus DB geladen")

    async def _persist(self, wf: Workflow) -> None:
        """Aktuellen Workflow-Zustand best-effort in die DB schreiben."""
        await self._repo.save(
            workflow_id=wf.workflow_id,
            title=wf.title,
            state=wf.state.value,
            data=wf.model_dump(mode="json"),
        )

    async def create_workflow(self, request: WorkflowRequest) -> Workflow:
        await self._ensure_loaded()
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
        await self._persist(wf)
        logger.info(f"  ✓ Workflow {wf.workflow_id[:8]}...")
        return wf

    async def get_workflow(self, workflow_id: str) -> Workflow | None:
        await self._ensure_loaded()
        # Queue-Backend: immer frisch aus der DB laden (Worker schreibt dort).
        if self._cross_process:
            data = await self._repo.get(workflow_id)
            if data:
                try:
                    wf = Workflow.model_validate(data)
                    self._workflows[workflow_id] = wf
                    return wf
                except Exception as exc:
                    logger.warning(f"Workflow {workflow_id[:8]} nicht ladbar: {exc}")
            return self._workflows.get(workflow_id)

        wf = self._workflows.get(workflow_id)
        if wf is None:
            data = await self._repo.get(workflow_id)
            if data:
                try:
                    wf = Workflow.model_validate(data)
                    self._workflows[workflow_id] = wf
                except Exception as exc:
                    logger.warning(f"Workflow {workflow_id[:8]} nicht ladbar: {exc}")
        return wf

    async def update_workflow_state(self, workflow_id: str, state: WorkflowState) -> Workflow | None:
        wf = await self.get_workflow(workflow_id)
        if wf:
            wf.state = state
            wf.updated_at = datetime.utcnow()
            if state in (WorkflowState.COMPLETED, WorkflowState.FAILED, WorkflowState.CANCELLED):
                wf.completed_at = datetime.utcnow()
            await self._persist(wf)
        return wf

    async def add_task(self, workflow_id: str, task: Task) -> Workflow | None:
        wf = await self.get_workflow(workflow_id)
        if wf:
            wf.tasks.append(task)
            wf.updated_at = datetime.utcnow()
            await self._persist(wf)
        return wf

    async def update_task(self, workflow_id: str, task: Task) -> Workflow | None:
        wf = await self.get_workflow(workflow_id)
        if wf:
            for i, t in enumerate(wf.tasks):
                if t.task_id == task.task_id:
                    wf.tasks[i] = task
                    break
            wf.updated_at = datetime.utcnow()
            await self._persist(wf)
        return wf

    async def get_workflow_status(self, workflow_id: str) -> WorkflowStatus | None:
        wf = await self.get_workflow(workflow_id)
        if not wf:
            return None
        current = next(
            (t for t in wf.tasks if t.state.name in ("PENDING", "ASSIGNED", "IN_PROGRESS")), None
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
        await self._ensure_loaded()
        # Queue-Backend: aktuelle Liste frisch aus der DB (andere Prozesse
        # schreiben dort), damit keine Workflows fehlen/veraltet sind.
        if self._cross_process:
            self._workflows.clear()
            for data in await self._repo.all():
                try:
                    wf = Workflow.model_validate(data)
                    self._workflows[wf.workflow_id] = wf
                except Exception as exc:
                    logger.warning(f"Persistierter Workflow nicht ladbar: {exc}")
        return [s for wid in list(self._workflows) if (s := await self.get_workflow_status(wid))]

    async def recover_interrupted(self) -> int:
        """Beim Start: Workflows, die in einem laufenden Zustand „eingefroren"
        sind (Server-Neustart killte ihren Hintergrund-Task), als fehlgeschlagen
        markieren – sonst hängen sie im Dashboard ewig auf „läuft".
        """
        await self._ensure_loaded()
        running = (WorkflowState.CREATED, WorkflowState.PLANNING,
                   WorkflowState.IN_PROGRESS, WorkflowState.WAITING_FOR_AGENTS)
        open_states = (TaskState.PENDING, TaskState.ASSIGNED, TaskState.IN_PROGRESS)
        count = 0
        for wf in self._workflows.values():
            if wf.state in running:
                wf.state = WorkflowState.FAILED
                wf.completed_at = datetime.utcnow()
                for t in wf.tasks:
                    if t.state in open_states:
                        t.state = TaskState.FAILED
                        t.output_data = {**(t.output_data or {}),
                                         "error": "Unterbrochen (Server-Neustart)"}
                await self._persist(wf)
                count += 1
        if count:
            logger.warning(f"  ⚠ {count} unterbrochene(n) Workflow(s) als fehlgeschlagen markiert")
        return count

    async def reset(self) -> None:
        count = len(self._workflows)
        self._workflows.clear()
        deleted = await self._repo.delete_all()
        logger.warning(f"Workflows gelöscht: {count} (Cache), {deleted} (DB)")

    async def reconcile_orphaned(self, active_ids: set[str]) -> int:
        """Beim Start verwaiste Workflows aufräumen.

        Da Workflows als In-Process-Hintergrund-Tasks laufen, gehen sie bei einem
        Server-Neustart verloren und blieben sonst für immer auf einem nicht-
        terminalen Zustand (z. B. ``in_progress``) hängen. Diese Methode markiert
        alle nicht-terminalen Workflows, die NICHT aktiv laufen (``active_ids``),
        samt ihrer offenen Tasks als ``FAILED`` (Grund: unterbrochen).

        Gibt die Anzahl bereinigter Workflows zurück.
        """
        await self._ensure_loaded()
        reconciled = 0
        for wid, wf in list(self._workflows.items()):
            if wf.state not in _NON_TERMINAL_WF or wid in active_ids:
                continue
            for t in wf.tasks:
                if t.state in _OPEN_TASK_STATES:
                    t.state = TaskState.FAILED
                    t.output_data = {"error": "Unterbrochen durch Server-Neustart"}
            wf.state = WorkflowState.FAILED
            wf.completed_at = datetime.utcnow()
            wf.updated_at = datetime.utcnow()
            await self._persist(wf)
            reconciled += 1
        if reconciled:
            logger.warning(
                f"  ⚠ {reconciled} verwaiste(r) Workflow(s) beim Start auf FAILED gesetzt"
            )
        return reconciled


# Prozessweiter Singleton: Der Workflow-Store muss über alle Aufrufer
# (Orchestrator, API-Routen, Admin) hinweg geteilt werden, sonst sehen
# GET/LIST/Reset einen leeren Store.
_workflow_manager_instance: WorkflowManager | None = None


def get_workflow_manager() -> WorkflowManager:
    """Liefert die prozessweit geteilte WorkflowManager-Instanz."""
    global _workflow_manager_instance
    if _workflow_manager_instance is None:
        _workflow_manager_instance = WorkflowManager()
    return _workflow_manager_instance
