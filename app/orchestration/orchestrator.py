"""Zentraler WorkflowOrchestrator – managed den gesamten Workflow-Lebenszyklus."""

from __future__ import annotations

import asyncio

from loguru import logger

from app.agents import AgentRegistry
from app.agents.base_agent import BaseAgent
from app.communication.status import get_status_tracker
from app.config import settings
from app.models.enums import AgentRole, TaskState, WorkflowState
from app.models.schemas import Task, Workflow, WorkflowRequest
from app.orchestration.planner import Planner
from app.orchestration.workflow import get_workflow_manager
from app.rag.engine import get_rag_engine


class WorkflowOrchestrator:
    """
    Zentraler Orchestrator.

    Flow:
    1. WorkflowRequest empfangen
    2. OrchestratorAgent erstellt Plan
    3. Planner sortiert Tasks topologisch
    4. Tasks Level für Level parallel ausführen
    5. Agenten melden Status via Bus
    6. Ergebnisse fließen ins RAG
    """

    def __init__(self) -> None:
        self._workflow_manager = get_workflow_manager()
        self._planner = Planner()
        self._status_tracker = get_status_tracker()
        self._rag_engine = get_rag_engine()
        # Hintergrund-Tasks je Workflow-ID -> ermöglicht gezielten Abbruch (Stop).
        self._bg_tasks: dict[str, asyncio.Task] = {}
        AgentRegistry.initialize()

    async def start_workflow(self, request: WorkflowRequest) -> Workflow:
        """Nimmt den Workflow an, startet die Ausführung im Hintergrund und
        kehrt sofort zurück. Der Fortschritt wird über GET /workflows/{id}
        abgefragt (der lange LLM/RAG-Lauf blockiert nicht den Request).
        """
        logger.info("═" * 50)
        logger.info(f"  Workflow angenommen: {request.title}")
        logger.info("═" * 50)

        workflow = await self._workflow_manager.create_workflow(request)
        await self._workflow_manager.update_workflow_state(
            workflow.workflow_id, WorkflowState.PLANNING
        )
        wid = workflow.workflow_id

        if (settings.workflow_backend or "").strip().lower() == "queue":
            # Ausführung an einen separaten Arq/Redis-Worker delegieren
            # (horizontal skalierbar). Fällt Redis aus, degradiert es auf den
            # In-Process-Pfad, damit der Request nicht scheitert.
            try:
                from app.queue.redis_queue import enqueue_workflow

                await enqueue_workflow(wid)
                return await self._workflow_manager.get_workflow(wid) or workflow
            except Exception as exc:
                logger.warning(
                    f"Queue nicht erreichbar ({exc}) – führe {wid[:8]} in-process aus"
                )

        # In-Process: Hintergrund-Task; Referenz je Workflow halten (GC + Abbruch).
        bg = asyncio.create_task(self.run_workflow_now(wid))
        self._bg_tasks[wid] = bg
        bg.add_done_callback(lambda _t, k=wid: self._bg_tasks.pop(k, None))

        return await self._workflow_manager.get_workflow(wid) or workflow

    async def cancel_workflow(self, workflow_id: str) -> bool:
        """Bricht einen laufenden Workflow SOFORT ab.

        Cancelt den Hintergrund-Task (unterbricht auch den laufenden LLM-Request
        an LM Studio, da die HTTP-Verbindung geschlossen wird) und markiert den
        Workflow sowie alle offenen Tasks als CANCELLED.
        Gibt True zurück, wenn der Workflow existierte.
        """
        task = self._bg_tasks.pop(workflow_id, None)
        if task and not task.done():
            task.cancel()
            logger.warning(f"  ⛔ Workflow {workflow_id[:8]} abgebrochen (Stop)")

        wf = await self._workflow_manager.get_workflow(workflow_id)
        if wf is None:
            return False
        for t in wf.tasks:
            if t.state in (TaskState.PENDING, TaskState.ASSIGNED, TaskState.IN_PROGRESS):
                t.state = TaskState.CANCELLED
                await self._workflow_manager.update_task(workflow_id, t)
        await self._workflow_manager.update_workflow_state(workflow_id, WorkflowState.CANCELLED)
        return True

    async def cancel_all(self) -> int:
        """Bricht ALLE laufenden Workflows sofort ab (Not-Stop)."""
        ids = list(self._bg_tasks.keys())
        for wid in ids:
            await self.cancel_workflow(wid)
        logger.warning(f"  ⛔ Not-Stop: {len(ids)} Workflow(s) abgebrochen")
        return len(ids)

    async def reconcile_orphaned_workflows(self) -> int:
        """Beim Start unterbrochene Workflows bereinigen (siehe WorkflowManager).

        Nur im In-Process-Backend: dort kennt der Web-Prozess alle laufenden
        Workflows. Im Queue-Backend laufen sie in separaten Workern – der
        Web-Prozess darf sie nicht als verwaist markieren (das erledigt der
        Worker/die Job-Retry-Semantik von Arq).
        """
        if (settings.workflow_backend or "").strip().lower() == "queue":
            return 0
        return await self._workflow_manager.reconcile_orphaned(set(self._bg_tasks.keys()))

    async def shutdown(self, grace_seconds: float = 5.0) -> None:
        """Graceful Shutdown: laufende Workflow-Tasks abbrechen und als FAILED
        markieren, damit kein Workflow als „läuft" hängen bleibt (Deploy/Neustart).
        """
        ids = list(self._bg_tasks.keys())
        if not ids:
            return
        logger.warning(f"  Shutdown: breche {len(ids)} laufende(n) Workflow(s) ab")
        pending = []
        for wid in ids:
            task = self._bg_tasks.get(wid)
            if task and not task.done():
                task.cancel()
                pending.append(task)
        if pending:
            await asyncio.wait(pending, timeout=grace_seconds)
        # Nach dem Abbruch nicht-terminale, nicht mehr aktive Workflows aufräumen.
        await self._workflow_manager.reconcile_orphaned(set(self._bg_tasks.keys()))

    async def run_workflow_now(self, workflow_id: str) -> None:
        """Planung + level-weise Ausführung eines Workflows.

        Wird sowohl vom In-Process-Hintergrund-Task als auch vom Arq-Worker
        aufgerufen. Der Ausführungskontext wird aus ``workflow.metadata``
        rekonstruiert (der Worker hat kein WorkflowRequest-Objekt).
        """
        try:
            try:
                await self._rag_engine.initialize()
            except Exception as exc:
                logger.warning(f"RAG nicht initialisiert (degraded): {exc}")

            workflow = await self._workflow_manager.get_workflow(workflow_id)
            if workflow is None:
                logger.error(f"Workflow {workflow_id} nicht gefunden – Abbruch")
                return

            context = (workflow.metadata or {}).get("context", "")

            # Planung durch OrchestratorAgent (mit Retry + Lernen)
            orchestrator = AgentRegistry.get_orchestrator()
            planning_task = Task(
                workflow_id=workflow_id,
                title=f"Planung: {workflow.title}",
                description=workflow.description,
                assigned_role=AgentRole.ORCHESTRATOR,
                input_data={
                    "title": workflow.title,
                    "description": workflow.description,
                    "context": context,
                },
            )
            await self._workflow_manager.add_task(workflow_id, planning_task)
            planned_task = await orchestrator.run(planning_task)
            await self._workflow_manager.update_task(workflow_id, planned_task)

            if planned_task.state == TaskState.FAILED:
                await self._workflow_manager.update_workflow_state(
                    workflow_id, WorkflowState.FAILED
                )
                return

            # Tasks aus Plan extrahieren (depends_on sind hier TITEL)
            new_tasks: list[Task] = []
            for task_data in planned_task.output_data.get("planned_tasks", []):
                task = Task(
                    workflow_id=workflow_id,
                    title=task_data.get("title", "Unnamed"),
                    description=task_data.get("description", ""),
                    assigned_role=AgentRole(task_data.get("assigned_role", "requirements")),
                    depends_on=task_data.get("depends_on", []),
                    priority=task_data.get("priority", 0),
                    input_data=task_data.get("input_data", {}),
                )
                new_tasks.append(task)

            # Titel -> neue task_id abbilden (normalisiert: Groß/Klein + Whitespace).
            def _norm(s: str) -> str:
                return " ".join(str(s).lower().split())

            title_to_id = {_norm(t.title): t.task_id for t in new_tasks}
            for task in new_tasks:
                task.depends_on = [
                    title_to_id[_norm(d)] for d in task.depends_on if _norm(d) in title_to_id
                ]
                await self._workflow_manager.add_task(workflow_id, task)

            workflow = await self._workflow_manager.get_workflow(workflow_id)
            if workflow is None:
                return

            # Tasks sortieren und Level für Level ausführen
            levels = self._planner.sort_tasks(workflow)
            logger.info(f"  {len(workflow.tasks)} Tasks in {len(levels)} Leveln")
            await self._workflow_manager.update_workflow_state(
                workflow_id, WorkflowState.IN_PROGRESS
            )

            for level_idx, level_tasks in enumerate(levels):
                logger.info(f"  Level {level_idx + 1}/{len(levels)}: {len(level_tasks)} Tasks")
                coros = []
                exec_tasks = []  # nur Tasks mit Agent -> Ausrichtung zu results
                for task in level_tasks:
                    # Bereits erledigte Tasks (z. B. der vorab ausgeführte
                    # Planungs-Task) nicht erneut ausführen.
                    if task.state in (
                        TaskState.COMPLETED,
                        TaskState.FAILED,
                        TaskState.CANCELLED,
                    ):
                        continue
                    agent = (
                        AgentRegistry.get_agent(task.assigned_role.value)
                        if task.assigned_role
                        else None
                    )
                    if not agent:
                        task.state = TaskState.FAILED
                        task.output_data = {"error": f"Kein Agent für {task.assigned_role}"}
                        await self._workflow_manager.update_task(workflow_id, task)
                        continue
                    context = await self._collect_context(workflow, task)
                    # Task als laufend markieren und persistieren, BEVOR der Agent
                    # startet – so zeigt das Live-Dashboard „arbeitet" statt erst
                    # beim Fertigwerden. Läuft pro Level parallel.
                    task.state = TaskState.IN_PROGRESS
                    await self._workflow_manager.update_task(workflow_id, task)
                    exec_tasks.append(task)
                    coros.append(self._execute_task(task, agent, context))

                results = await asyncio.gather(*coros, return_exceptions=True)
                for task, result in zip(exec_tasks, results):
                    if isinstance(result, Exception):
                        task.state = TaskState.FAILED
                        task.output_data = {"error": str(result)}
                    else:
                        task = result
                    await self._workflow_manager.update_task(workflow_id, task)

                # Frischen Stand für _collect_context des nächsten Levels holen
                workflow = await self._workflow_manager.get_workflow(workflow_id) or workflow

            fresh = await self._workflow_manager.get_workflow(workflow_id) or workflow
            has_failures = any(t.state == TaskState.FAILED for t in fresh.tasks)
            final_state = WorkflowState.FAILED if has_failures else WorkflowState.COMPLETED
            await self._workflow_manager.update_workflow_state(workflow_id, final_state)

            ok = sum(1 for t in fresh.tasks if t.state == TaskState.COMPLETED)
            logger.info(f"  Workflow beendet: {final_state.value} ({ok}/{len(fresh.tasks)} ok)")
        except Exception as exc:
            logger.exception(f"Workflow {workflow_id} abgebrochen: {exc}")
            await self._workflow_manager.update_workflow_state(workflow_id, WorkflowState.FAILED)

    async def _execute_task(self, task: Task, agent: BaseAgent, context: str | None = None) -> Task:
        try:
            # agent.run() = Ausführung mit automatischem Retry + Lernen aus Fehlern
            return await asyncio.wait_for(agent.run(task, context=context), timeout=settings.default_timeout_seconds)
        except asyncio.TimeoutError:
            task.state = TaskState.FAILED
            task.output_data = {"error": "Timeout"}
            return task

    async def _collect_context(self, workflow: Workflow, task: Task) -> str | None:
        completed = [t for t in workflow.tasks if t.state == TaskState.COMPLETED and t.task_id != task.task_id]
        if not completed:
            return None
        parts = []
        for ct in completed:
            out = ct.output_data or {}
            summary = next((v for v in [out.get(k) for k in ["summary", "analysis", "architecture", "backend", "frontend", "database", "devops", "qa", "security", "documentation", "github"]] if isinstance(v, str) and len(v) > 20), None)
            if summary:
                parts.append(f"### {ct.title} ({ct.assigned_role.value})\n{summary[:500]}")
            else:
                # RAG-Fallback robust kapseln: ein DB-/RAG-Ausfall darf den
                # Workflow NICHT abbrechen – dann eben ohne diesen Kontext weiter.
                try:
                    rag = await self._rag_engine.query_for_agent(query=f"Ergebnis von {ct.title}", agent_role=ct.assigned_role, top_k=2)
                    if "no relevant context" not in rag.lower():
                        parts.append(f"### {ct.title}\n{rag[:500]}")
                except Exception as exc:
                    logger.warning(f"Kontext-Sammlung (RAG) übersprungen (degraded): {exc}")
        return "\n\n".join(parts) if parts else None


_orchestrator_instance: WorkflowOrchestrator | None = None

def get_orchestrator() -> WorkflowOrchestrator:
    global _orchestrator_instance
    if _orchestrator_instance is None:
        _orchestrator_instance = WorkflowOrchestrator()
    return _orchestrator_instance