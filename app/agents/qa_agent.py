"""QA Agent – Teststrategien, Testfälle, Code-Review."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class QAAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(role=AgentRole.QA)
        self._capabilities = ["Teststrategie", "Unit/Integration/E2E-Tests", "Testabdeckung", "Code-Review", "Lasttests"]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **QA Agent**. Stelle Qualität durch Teststrategien und Reviews sicher. Liefere Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[QAAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte QA")
            rag_context = await self.retrieve_context(query=f"QA: {task.title}", top_k=5)
            result = await self.think(task=task, context=context)
            await self.share_with_team(workflow_id=task.workflow_id, content=f"## QA: {task.title}\n\n{result}", metadata={"doc_type": "qa"})
            task.output_data = {"qa": result}
            task.state = TaskState.COMPLETED
            await self.report_status(task, TaskState.COMPLETED, "QA abgeschlossen")
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task