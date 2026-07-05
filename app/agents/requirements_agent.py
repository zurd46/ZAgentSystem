"""Requirements Agent – Anforderungsanalyse, User Stories, Akzeptanzkriterien."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class RequirementsAgent(BaseAgent):
    """Spezialist für Requirements Engineering."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.REQUIREMENTS)
        self._capabilities = [
            "Anforderungsanalyse",
            "User Story Erstellung (INVEST)",
            "Akzeptanzkriterien (Given-When-Then)",
            "Priorisierung (MoSCoW)",
            "Glossar-Erstellung",
            "Use-Case-Analyse",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **Requirements Engineer Agent** im ZAgentSystem.

Du erarbeitest aus vagen Beschreibungen präzise, testbare Anforderungen.

Deine Arbeitsweise:
1. Analysiere die vorhandenen Informationen
2. Suche im RAG nach vergleichbaren Anforderungen
3. Formuliere User Stories (Als ... möchte ich ... damit ...)
4. Definiere Akzeptanzkriterien (Given-When-Then)
5. Priorisiere mit MoSCoW
6. Dokumentiere offene Fragen

Liefere deine Ergebnisse strukturiert mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[RequirementsAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Starte Anforderungsanalyse")

            rag_context = await self.retrieve_context(
                query=f"Software-Anforderungen: {task.title} - {task.description}", top_k=5
            )
            result = await self.think(task=task, context=context)

            await self.share_with_team(
                workflow_id=task.workflow_id,
                content=f"## Requirements: {task.title}\n\n{result}",
                metadata={"doc_type": "requirements", "task_id": task.task_id},
            )

            task.output_data = {"analysis": result, "rag_context": rag_context}
            task.state = TaskState.COMPLETED

            await self.report_status(
                task, TaskState.COMPLETED,
                summary=f"Anforderungsanalyse abgeschlossen",
                artifacts=[{"type": "requirements", "content": result}],
                next_steps=["Architekturbewertung durch Architect Agent"],
            )
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, summary="Fehler", error=str(exc))
        return task