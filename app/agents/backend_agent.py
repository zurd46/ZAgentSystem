from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class BackendAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.BACKEND)
        self._capabilities = ["API-Design", "Business-Logik", "Service-Layer", "Auth/Authz", "Caching"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **Backend Developer**. Implementiere APIs und Services. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[BackendAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Backend")
            result = await self.think(task=task, context=context)
            await self.share_with_team(task.workflow_id, f"## Backend: {task.title}\n\n{result}", {"doc_type": "backend"})
            task.output_data = {"backend": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Backend abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task