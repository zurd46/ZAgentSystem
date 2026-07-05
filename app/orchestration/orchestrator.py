"""Zentraler WorkflowOrchestrator – managed den gesamten Workflow-Lebenszyklus."""

from __future__ import annotations

import asyncio
from typing import Any

from loguru import logger

from app.agents import AgentRegistry
from app.agents.base_agent import BaseAgent
from app.communication.status import get_status_tracker
from app.config import settings
from app.models.enums import AgentRole, TaskState, WorkflowState
from app.models.schemas import Task, Workflow, WorkflowRequest
from app.orchestration.planner import Planner
from app.orchestration.workflow import WorkflowManager
from app.rag.engine import get_rag_engine


class WorkflowOrchestrator:
    """
    Zentraler Orchestrator – managed den gesamten Workflow-Lebenszyklus.

    Flow:
    1. Prompt/WorkflowRequest empfangen
    2. OrchestratorAgent erstellt Plan (Task-Zerlegung via LLM)
    3. Planner bestimmt optimale Ausführungsreihenfolge (topologisch, parallel)
    4. Tasks werden an spezialisierte Agenten delegiert
    5. Agenten melden Status via Communication Bus
    6. Orchestrator überwacht und adaptiert bei Fehlern
    7. Alle Ergebnisse fließen ins RAG für Cross-Agent-Kommunikation
    """

    def __init__(self) -> None:
        self._workflow_manager = WorkflowManager()
        self._planner = Planner()
        self._status_tracker = get_status_tracker()
        self._rag_engine = get_rag_engine()

        # AgentRegistry initialisieren (falls noch nicht geschehen)
        AgentRegistry.initialize()

    async def start_workflow(self, request: WorkflowRequest) -> Workflow:
        """
        Startet einen neuen Workflow.

        Komplette Pipeline:
        1. RAG initialisieren
        2. Workflow erstellen
        3. OrchestratorAgent plant Tasks
        4. Tasks in den Workflow einfügen
        5. Planner sortiert Tasks in parallele Levels
        6. Tasks Level für Level ausführen
        7. Workflow abschließen
        """
        logger.info(f"═" * 50)
        logger.info(f"  Workflow gestartet: {request.title}")
        logger.info(f"  Beschreibung: {request.description[:80]}...")
        logger.info(f"═" * 50)

        # 1. RAG initialisieren
        await self._rag_engine.initialize()

        # 2. Workflow erstellen
        workflow = await self._workflow_manager.create_workflow(request)
        await self._workflow_manager.update_workflow_state(
            workflow.workflow_id, WorkflowState.PLANNING
        )

        # 3. OrchestratorAgent plant Tasks
        logger.info(f"  [Orchestrator] Plane Tasks für {workflow.workflow_id[:8]}...")
        orchestrator = AgentRegistry.get_orchestrator()

        planning_task = Task(
            workflow_id=workflow.workflow_id,
            title=f"Planung: {workflow.title}",
            description=workflow.description,
            assigned_role=AgentRole.ORCHESTRATOR,
            input_data={
                "title": workflow.title,
                "description": workflow.description,
                "context": request.context,
                "requirements": request.requirements,
            },
        )

        await self._workflow_manager.add_task(workflow.workflow_id, planning_task)
        planned_task = await orchestrator.execute(planning_task)
        await self._workflow_manager.update_task(workflow.workflow_id, planned_task)

        if planned_task.state == TaskState.FAILED:
            await self._workflow_manager.update_workflow_state(
                workflow.workflow_id, WorkflowState.FAILED
            )
            logger.error("✗ Workflow-Planung fehlgeschlagen")
            return workflow

        # 4. Geplante Tasks extrahieren und in Workflow einfügen
        planned_tasks_data = planned_task.output_data.get("planned_tasks", [])
        for task_data in planned_tasks_data:
            task = Task(
                workflow_id=workflow.workflow_id,
                title=task_data.get("title", "Unnamed"),
                description=task_data.get("description", ""),
                assigned_role=AgentRole(task_data.get("assigned_role", "requirements")),
                depends_on=task_data.get("depends_on", []),
                priority=task_data.get("priority", 0),
                input_data=task_data.get("input_data", {}),
            )
            await self._workflow_manager.add_task(workflow.workflow_id, task)

        # Workflow mit allen Tasks neu laden
        workflow = await self._workflow_manager.get_workflow(workflow.workflow_id)
        if not workflow:
            logger.error("Workflow nach Planung nicht gefunden")
            return workflow  # type: ignore

        # 5. Tasks mit Planner sortieren (topologische Sortierung → parallele Levels)
        levels = self._planner.sort_tasks(workflow)

        logger.info(
            f"  [Orchestrator] Führe {len(workflow.tasks)} Tasks aus "
            f"in {len(levels)} parallelen Levels"
        )

        # 6. Tasks Level für Level ausführen
        await self._workflow_manager.update_workflow_state(
            workflow.workflow_id, WorkflowState.IN_PROGRESS
        )

        for level_idx, level_tasks in enumerate(levels):
            logger.info(
                f"  Level {level_idx + 1}/{len(levels)}: "
                f"{len(level_tasks)} Tasks"
            )

            # Tasks in diesem Level parallel ausführen
            tasks_in_progress = []
            for task in level_tasks:
                agent = AgentRegistry.get_agent(task.assigned_role.value) if task.assigned_role else None
                if agent is None:
                    logger.warning(f"  ⚠ Kein Agent für Rolle {task.assigned_role}")
                    task.state = TaskState.FAILED
                    task.output_data = {"error": f"Kein Agent für Rolle {task.assigned_role}"}
                    await self._workflow_manager.update_task(
                        workflow.workflow_id, task
                    )
                    continue

                logger.info(
                    f"  → Delegiere '{task.title}' an {task.assigned_role.value}"
                )

                # Kontext aus vorherigen Tasks sammeln
                context = await self._collect_context(workflow, task)
                tasks_in_progress.append(self._execute_task(task, agent, context))

            # Auf alle Tasks in diesem Level warten
            results = await asyncio.gather(*tasks_in_progress, return_exceptions=True)

            for task, result in zip(level_tasks, results):
                if isinstance(result, Exception):
                    logger.error(f"  ✗ Task '{task.title}' fehlgeschlagen: {result}")
                    task.state = TaskState.FAILED
                    task.output_data = {"error": str(result)}
                else:
                    task = result
                    if task.state == TaskState.COMPLETED:
                        logger.info(f"  ✓ Task '{task.title}' abgeschlossen")
                    else:
                        logger.warning(f"  ⚠ Task '{task.title}' -> {task.state.value}")

                await self._workflow_manager.update_task(workflow.workflow_id, task)

        # 7. Workflow abschließen
        has_failures = any(t.state == TaskState.FAILED for t in workflow.tasks)
        final_state = WorkflowState.FAILED if has_failures else WorkflowState.COMPLETED

        await self._workflow_manager.update_workflow_state(
            workflow.workflow_id, final_state
        )

        completed = sum(1 for t in workflow.tasks if t.state == TaskState.COMPLETED)
        total = len(workflow.tasks)
        logger.info(f"═" * 50)
        logger.info(f"  Workflow {workflow.workflow_id[:8]}... beendet: {final_state.value}")
        logger.info(f"  Tasks: {completed}/{total} erfolgreich")
        logger.info(f"═" * 50)

        return workflow

    async def _execute_task(
        self, task: Task, agent: BaseAgent, context: str | None = None
    ) -> Task:
        """Führt einen einzelnen Task via Agent aus (mit Timeout)."""
        try:
            result = await asyncio.wait_for(
                agent.execute(task, context=context),
                timeout=settings.default_timeout_seconds,
            )
            return result
        except asyncio.TimeoutError:
            logger.error(
                f"Task '{task.title}' timeout nach {settings.default_timeout_seconds}s"
            )
            task.state = TaskState.FAILED
            task.output_data = {"error": "Timeout"}
            return task

    async def _collect_context(self, workflow: Workflow, task: Task) -> str | None:
        """
        Sammelt Kontext aus bereits abgeschlossenen Tasks im Workflow,
        damit der aktuelle Task vollständiges Wissen hat.
        """
        completed = [
            t
            for t in workflow.tasks
            if t.state == TaskState.COMPLETED and t.task_id != task.task_id
        ]
        if not completed:
            return None

        context_parts = []
        for ct in completed:
            output = ct.output_data or {}
            summary = output.get("summary", "") or output.get("analysis", "") or output.get("architecture", "") or ""
            if isinstance(summary, str) and len(summary) > 20:
                context_parts.append(f"### {ct.title} ({ct.assigned_role.value})\n{summary[:500]}")
            else:
                # Aus RAG holen
                rag_result = await self._rag_engine.query_for_agent(
                    query=f"Ergebnis von {ct.title}",
                    agent_role=ct.assigned_role,
                    top_k=2,
                )
                if "no relevant context" not in rag_result.lower():
                    context_parts.append(f"### {ct.title}\n{rag_result[:500]}")

        return "\n\n".join(context_parts) if context_parts else None


# Globaler Singleton
_orchestrator_instance: WorkflowOrchestrator | None = None


def get_orchestrator() -> WorkflowOrchestrator:
    """Globalen Orchestrator-Singleton abrufen."""
    global _orchestrator_instance
    if _orchestrator_instance is None:
        _orchestrator_instance = WorkflowOrchestrator()
    return _orchestrator_instance