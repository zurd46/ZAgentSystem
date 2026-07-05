from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task
from app.workspace import get_workspace
from app.workspace.writer import CODE_FILE_INSTRUCTIONS

class BackendAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.BACKEND)
        self._capabilities = ["API-Design", "Business-Logik", "Service-Layer", "Auth/Authz", "Caching"]
    @property
    def system_prompt(self) -> str:
        return (
            "Du bist der **Backend Developer**. Implementiere das Backend als echten, "
            "lauffähigen Code: REST-API-Endpunkte, Business-Logik, Service-Layer, "
            "Datenmodelle, Auth und Konfiguration – passend zur Architektur der anderen Agenten. "
            "Schreibe vollständige Dateien (z. B. FastAPI/Express), inkl. Abhängigkeiten "
            "(requirements.txt/package.json)." + CODE_FILE_INSTRUCTIONS
        )
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[BackendAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Backend")
            result = await self.think(task=task, context=context)
            files = get_workspace().extract_and_write(task.workflow_id, result)
            await self.share_with_team(task.workflow_id, f"## Backend: {task.title}\n\n{result}", {"doc_type": "backend"})
            task.output_data = {"backend": result, "files": files}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, f"Backend abgeschlossen ({len(files)} Dateien)",
                                     artifacts=[{"type": "code", "files": files}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task
