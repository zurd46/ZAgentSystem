"""Documentation Agent – Technische Dokumentation, API-Docs, READMEs."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class DocumentationAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.DOCUMENTATION)
        self._capabilities = ["Technische Dokumentation", "API-Docs (OpenAPI)", "ADRs", "READMEs", "Changelogs"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Documentation Agent**. Erstelle vollständige, konsistente Dokumentation aus allen Artefakten. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[DocumentationAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Dokumentation")
            # Sammle Kontext aus allen Bereichen
            arch = await self.retrieve_context(query=f"Doku Architektur: {task.title}", top_k=2, additional_filters={"doc_type": "architecture"})
            backend = await self.retrieve_context(query=f"Doku Backend: {task.title}", top_k=2)
            combined = f"## Architecture\n{arch}\n\n## Backend\n{backend}"
            result = await self.think(task=task, context=f"Gesammelte Artefakte:\n\n{combined}")
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## Docs: {task.title}\n\n{result}", metadata={"doc_type": "documentation"})
            task.output_data = {"documentation": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Dokumentation erstellt")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task