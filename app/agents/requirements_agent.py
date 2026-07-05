from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class RequirementsAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.REQUIREMENTS)
        self._capabilities = ["Anforderungsanalyse", "User Stories (INVEST)", "Akzeptanzkriterien (GWT)", "MoSCoW-Priorisierung", "Glossar"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **Requirements Engineer**. Erarbeite präzise, testbare Anforderungen. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[RequirementsAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Analyse")
            result = await self.think(task=task, context=context)
            await self.share_with_team(task.workflow_id, f"## Requirements: {task.title}\n\n{result}", {"doc_type": "requirements"})
            task.output_data = {"analysis": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Analyse abgeschlossen", artifacts=[{"type": "requirements", "content": result}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task