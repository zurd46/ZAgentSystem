"""Database Agent – Schema-Design, Migrationen, Query-Optimierung."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class DatabaseAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DATABASE)
        self._capabilities = ["Schema-Design (ERD)", "SQL/NoSQL", "Index-Strategien", "Migrationen", "Query-Optimierung"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Database Agent**. Entwirf und optimiere Datenbankschemata. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DatabaseAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte DB-Design")
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## DB: {task.title}\n\n{result}", metadata={"doc_type": "database"})
            task.output_data = {"database": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "DB-Design abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task