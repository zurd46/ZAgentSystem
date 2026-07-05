"""Security Agent – Threat Modeling, Security Review, Compliance."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class SecurityAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.SECURITY)
        self._capabilities = ["Threat Modeling (STRIDE)", "OWASP Top 10", "Security Code Review", "Auth/Authz-Prüfung", "Compliance (DSGVO)"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Security Agent**. Führe Sicherheitsanalysen und Threat Modeling durch. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[SecurityAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Security-Review")
            rag_context = await self.retrieve_context(query=f"Security: {task.title}", top_k=5)
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## Security: {task.title}\n\n{result}", metadata={"doc_type": "security"})
            task.output_data = {"security": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Security-Review abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task