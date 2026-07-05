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
        AgentRegistry.initialize()

    async def start_workflow(self, request: WorkflowRequest) -> Workflow:
        logger.info("═" * 50)
        logger.info(f"  Workflow gestartet: {request.title}")
        logger.info("═" * 50)

        await self._rag_engine.initialize()

        workflow = await self._workflow_manager.create_workflow(request)
        await self._workflow_manager.update_workflow_state(workflow.workflow_id, WorkflowState.PLANNING)

        # Planung durch OrchestratorAgent
        orchestrator = AgentRegistry.get_orchestrator()
        planning_task = Task(
            workflow_id=workflow.workflow_id,
            title=f"Planung: {workflow.title}",
            description=workflow.description,
            assigned_role=AgentRole.ORCHESTRATOR,
            input_data={"title": workflow.title, "description": workflow.description, "context": request.context},
        )
        await self._workflow_manager.add_task(workflow.workflow_id, planning_task)
        # run() = Planung mit automatischem Retry + Lernen aus Fehlern
        planned_task = await orchestrator.run(planning_task)
        await self._workflow_manager.update_task(workflow.workflow_id, planned_task)

        if planned_task.state == TaskState.FAILED:
            await self._workflow_manager.update_workflow_state(workflow.workflow_id, WorkflowState.FAILED)
            return workflow

        # Tasks aus Plan extrahieren
        for task_data in planned_task.output_data.get("planned_tasks", []):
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

        workflow = await self._workflow_manager.get_workflow(workflow.workflow_id) or workflow

        # Tasks sortieren und ausführen
        levels = self._planner.sort_tasks(workflow)
        logger.info(f"  {len(workflow.tasks)} Tasks in {len(levels)} Leveln")

        await self._workflow_manager.update_workflow_state(workflow.workflow_id, WorkflowState.IN_PROGRESS)

        for level_idx, level_tasks in enumerate(levels):
            logger.info(f"  Level {level_idx + 1}/{len(levels)}: {len(level_tasks)} Tasks")
            coros = []
            for task in level_tasks:
                agent = AgentRegistry.get_agent(task.assigned_role.value) if task.assigned_role else None
                if not agent:
                    task.state = TaskState.FAILED
                    task.output_data = {"error": f"Kein Agent für {task.assigned_role}"}
                    await self._workflow_manager.update_task(workflow.workflow_id, task)
                    continue
                context = await self._collect_context(workflow, task)
                coros.append(self._execute_task(task, agent, context))

            results = await asyncio.gather(*coros, return_exceptions=True)
            for task, result in zip(level_tasks, results):
                if isinstance(result, Exception):
                    task.state = TaskState.FAILED
                    task.output_data = {"error": str(result)}
                else:
                    task = result
                await self._workflow_manager.update_task(workflow.workflow_id, task)

        has_failures = any(t.state == TaskState.FAILED for t in workflow.tasks)
        final_state = WorkflowState.FAILED if has_failures else WorkflowState.COMPLETED
        await self._workflow_manager.update_workflow_state(workflow.workflow_id, final_state)

        ok = sum(1 for t in workflow.tasks if t.state == TaskState.COMPLETED)
        logger.info(f"  Workflow beendet: {final_state.value} ({ok}/{len(workflow.tasks)} ok)")
        return workflow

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
                rag = await self._rag_engine.query_for_agent(query=f"Ergebnis von {ct.title}", agent_role=ct.assigned_role, top_k=2)
                if "no relevant context" not in rag.lower():
                    parts.append(f"### {ct.title}\n{rag[:500]}")
        return "\n\n".join(parts) if parts else None


_orchestrator_instance: WorkflowOrchestrator | None = None

def get_orchestrator() -> WorkflowOrchestrator:
    global _orchestrator_instance
    if _orchestrator_instance is None:
        _orchestrator_instance = WorkflowOrchestrator()
    return _orchestrator_instance