from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task
from app.workspace import get_workspace
from app.workspace.writer import CODE_FILE_INSTRUCTIONS

class DatabaseAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DATABASE)
        self._capabilities = ["Schema-Design", "SQL/NoSQL", "Index-Strategien", "Migrationen", "Query-Optimierung"]
    @property
    def system_prompt(self) -> str:
        return (
            "Du bist der **Database Agent**. Liefere das Datenbank-Schema als echten Code: "
            "SQL-DDL (CREATE TABLE, Indizes, Constraints) und/oder ORM-Modelle sowie "
            "Migrations-Dateien – passend zur Architektur und zum Backend. "
            "Schreibe vollständige Dateien (z. B. `schema.sql`, `migrations/001_init.sql`, "
            "ORM-Modelle)." + CODE_FILE_INSTRUCTIONS
        )
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DatabaseAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte DB-Design")
            result = await self.think(task=task, context=context)
            files = get_workspace().extract_and_write(task.workflow_id, result)
            await self.share_with_team(task.workflow_id, f"## DB: {task.title}\n\n{result}", {"doc_type": "database"})
            task.output_data = {"database": result, "files": files}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, f"DB-Design abgeschlossen ({len(files)} Dateien)",
                                     artifacts=[{"type": "code", "files": files}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task
