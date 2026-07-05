from __future__ import annotations
from loguru import logger
from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task

class ArchitectAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.ARCHITECT)
        self._capabilities = ["Systemarchitektur (C4)", "Tech-Stack", "Microservices", "API-Architektur", "ADRs"]
    @property
    def system_prompt(self) -> str:
        return "Du bist der **System Architect**. Entwirf Architektur basierend auf Anforderungen. Strukturierte Ausgabe mit ##-Überschriften."
    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[ArchitectAgent] {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Architektur")
            rag = await self.retrieve_context(query=f"Architektur: {task.title}", additional_filters={"doc_type": "requirements"})
            result = await self.think(task=task, context=context)
            await self.share_with_team(task.workflow_id, f"## Architecture: {task.title}\n\n{result}", {"doc_type": "architecture"})
            task.output_data = {"architecture": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "Architektur entworfen", artifacts=[{"type": "architecture", "content": result}])
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task