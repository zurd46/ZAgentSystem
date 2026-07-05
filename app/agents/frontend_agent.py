from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class FrontendAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.FRONTEND)
        self._capabilities = ["UI/UX-Design", "Komponenten", "State-Management", "Responsive Design", "a11y"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **Frontend Developer**. Implementiere UI basierend auf Architektur. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[FrontendAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Frontend")
            result = await self.think(task=task, context=context)
            await self.share_with_team(task.workflow_id, f"## Frontend: {task.title}\n\n{result}", {"doc_type": "frontend"})
            task.output_data = {"frontend": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Frontend abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task