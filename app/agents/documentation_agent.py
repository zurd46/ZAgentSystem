from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class DocumentationAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DOCUMENTATION)
        self._capabilities = ["Technische Dokumentation", "API-Docs", "ADRs", "READMEs", "Changelogs"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **Documentation Agent**. Erstelle vollständige Dokumentation. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DocumentationAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Doku")
            arch = await self.retrieve_context(query=f"Doku Architektur: {task.title}", top_k=2, additional_filters={"doc_type": "architecture"})
            backend = await self.retrieve_context(query=f"Doku Backend: {task.title}", top_k=2)
            result = await self.think(task=task, context=f"Artefakte:\n\n## Architecture\n{arch}\n\n## Backend\n{backend}")
            await self.share_with_team(task.workflow_id, f"## Docs: {task.title}\n\n{result}", {"doc_type": "documentation"})
            task.output_data = {"documentation": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Dokumentation erstellt")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task