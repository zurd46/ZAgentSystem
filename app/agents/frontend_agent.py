"""Frontend Agent – UI/UX, Komponenten, State-Management."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class FrontendAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.FRONTEND)
        self._capabilities = [
            "UI/UX-Design & Komponenten",
            "State-Management",
            "Responsive Design & a11y",
            "API-Integration",
            "Performance-Optimierung",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Frontend Developer Agent**. Implementiere die UI basierend auf Anforderungen und Architektur. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[FrontendAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Frontend-Design")
            rag_context = await self.retrieve_context(query=f"Frontend: {task.title}", top_k=3)
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## Frontend: {task.title}\n\n{result}", metadata={"doc_type": "frontend"})
            task.output_data = {"frontend": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Frontend abgeschlossen", artifacts=[{"type": "frontend", "content": result}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task