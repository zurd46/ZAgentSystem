from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task
from app.workspace import get_workspace
from app.workspace.writer import CODE_FILE_INSTRUCTIONS

class DocumentationAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DOCUMENTATION)
        self._capabilities = ["Technische Dokumentation", "API-Docs", "ADRs", "READMEs", "Changelogs"]
    @property
    def system_prompt(self) -> str:
        return (
            "Du bist der **Documentation Agent**. Erstelle die Projekt-Dokumentation als "
            "echte Dateien: eine vollständige `README.md` (Überblick, Setup/Installation, "
            "Start, Nutzung, Projektstruktur) und bei Bedarf weitere Docs unter `docs/`. "
            "Beziehe dich konkret auf den erzeugten Code." + CODE_FILE_INSTRUCTIONS
        )
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DocumentationAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Doku")
            arch = await self.retrieve_context(query=f"Doku Architektur: {task.title}", top_k=2, additional_filters={"doc_type": "architecture"})
            backend = await self.retrieve_context(query=f"Doku Backend: {task.title}", top_k=2)
            result = await self.think(task=task, context=f"Artefakte:\n\n## Architecture\n{arch}\n\n## Backend\n{backend}")
            files = get_workspace().extract_and_write(task.workflow_id, result)
            await self.share_with_team(task.workflow_id, f"## Docs: {task.title}\n\n{result}", {"doc_type": "documentation"})
            task.output_data = {"documentation": result, "files": files}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, f"Dokumentation erstellt ({len(files)} Dateien)",
                                     artifacts=[{"type": "code", "files": files}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task