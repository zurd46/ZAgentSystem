from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class SecurityAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.SECURITY)
        self._capabilities = ["Threat Modeling (STRIDE)", "OWASP Top 10", "Security Review", "Auth-Prüfung", "Compliance"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **Security Agent**. Führe Sicherheitsanalysen durch. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[SecurityAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Security-Review")
            result = await self.think(task=task, context=context)
            await self.share_with_team(task.workflow_id, f"## Security: {task.title}\n\n{result}", {"doc_type": "security"})
            task.output_data = {"security": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Security abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task