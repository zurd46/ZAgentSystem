"""Backend Agent – APIs, Business-Logik, Services."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class BackendAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.BACKEND)
        self._capabilities = ["API-Design (REST/GraphQL)", "Business-Logik", "Service-Layer", "Auth/Authz", "Caching"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Backend Developer Agent**. Implementiere serverseitige Logik und APIs. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[BackendAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Backend-Design")
            rag_context = await self.retrieve_context(query=f"Backend: {task.title}", top_k=3)
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## Backend: {task.title}\n\n{result}", metadata={"doc_type": "backend"})
            task.output_data = {"backend": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Backend abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task