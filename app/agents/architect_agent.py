"""Architect Agent – Systemarchitektur, Tech-Stack, ADRs."""

from __future__ import annotations

from loguru import logger

from app.agents.base_agent import BaseAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


class ArchitectAgent(BaseAgent):
    """Spezialist für Softwarearchitektur."""

    def __init__(self) -> None:
        super().__init__(role=AgentRole.ARCHITECT)
        self._capabilities = [
            "Systemarchitektur (C4-Modell)",
            "Tech-Stack-Empfehlungen",
            "Microservices-Design",
            "API-Architektur (REST/GraphQL/gRPC)",
            "Architecture Decision Records (ADRs)",
            "Qualitätsattribute (Skalierbarkeit, Security, Performance)",
        ]

    @property
    def system_prompt(self) -> str:
        return """Du bist der **System Architect Agent** im ZAgentSystem.

Du entwirfst die technische Architektur basierend auf den Anforderungen.

Deine Arbeitsweise:
1. Analysiere die Anforderungen aus dem RAG
2. Identifiziere Architektur-Risiken
3. Erstelle Architektur-Entwurf (C4-Kontext)
4. Dokumentiere Entscheidungen als ADRs
5. Bewerte den Tech-Stack

Liefere deine Ergebnisse mit ##-Überschriften."""

    async def execute(self, task: Task, context: str | None = None) -> Task:
        logger.info(f"[ArchitectAgent] Starte: {task.title}")
        try:
            await self.report_status(task, TaskState.IN_PROGRESS, "Beginne Architekturentwurf")

            rag_context = await self.retrieve_context(
                query=f"Architektur für: {task.title}", top_k=5,
                additional_filters={"doc_type": "requirements"},
            )
            result = await self.think(task=task, context=context)

            await self.share_with_team(
                workflow_id=task.workflow_id,
                content=f"## Architecture: {task.title}\n\n{result}",
                metadata={"doc_type": "architecture", "task_id": task.task_id},
            )

            task.output_data = {"architecture": result}
            task.state = TaskState.COMPLETED

            await self.report_status(
                task, TaskState.COMPLETED, "Architektur entworfen",
                artifacts=[{"type": "architecture", "content": result}],
                next_steps=["Frontend/Backend/Database Design"],
            )
        except Exception as exc:
            task.state = TaskState.FAILED
            task.output_data = {"error": str(exc)}
            await self.report_status(task, TaskState.FAILED, "Fehler", error=str(exc))
        return task