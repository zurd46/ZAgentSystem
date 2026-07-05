"""Basis-Agenten-Klasse – alle spezialisierten Agenten erben hiervon."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from app.communication.bus import get_communication_bus
from app.communication.status import get_status_tracker
from app.config import settings
from app.llm import build_chat_model, robust_ainvoke
from app.models.enums import AgentRole, TaskState
from app.models.schemas import AgentMessage, AgentStatus, Task
from app.rag.engine import get_rag_engine


class BaseAgent(ABC):
    """
    Abstrakte Basisklasse für alle Agenten.

    Bietet:
    - RAG-Kontextabruf
    - LLM-Invocation
    - Status-Reporting an den Orchestrator
    - Kommunikation via Bus
    - Cross-Agent-Wissensaustausch via RAG
    """

    def __init__(self, role: AgentRole) -> None:
        self.role = role
        self._llm: BaseChatModel | None = None
        self._bus = get_communication_bus()
        self._status_tracker = get_status_tracker()
        self._rag_engine = get_rag_engine()
        self._capabilities: list[str] = []

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Definiert die Expertise und das Verhalten dieses Agenten."""
        ...

    @property
    def llm(self) -> BaseChatModel:
        """Lazy-Initialisierung des LLM über die Provider-Factory.

        Nutzt Per-Agent-Overrides (Provider/Modell/Temperatur) anhand der Rolle.
        """
        if self._llm is None:
            self._llm = build_chat_model(role=self.role.value)
        return self._llm

    async def retrieve_context(
        self,
        query: str,
        top_k: int = 3,
        additional_filters: dict[str, Any] | None = None,
    ) -> str:
        """Relevantes Wissen aus dem RAG abrufen.

        Robust: Ein RAG-/DB-Ausfall darf den Agenten nicht blockieren – dann
        wird ohne Kontext weitergearbeitet (degraded), statt die Aufgabe
        scheitern zu lassen.
        """
        try:
            return await self._rag_engine.query_for_agent(
                query=query,
                agent_role=self.role,
                top_k=top_k,
            )
        except Exception as exc:
            logger.warning(f"[{self.role.value}] RAG-Kontext nicht verfügbar (degraded): {exc}")
            return "No relevant context found in the knowledge base."

    async def recall_lessons(self, task: Task, top_k: int = 3) -> str:
        """
        Frühere Fehler-Lektionen abrufen, die semantisch zur aktuellen Aufgabe
        passen – so lernt der Agent aus Fehlern vergangener Läufe.

        Robust: Ein RAG-Fehler blockiert das Arbeiten nicht (liefert dann "").
        """
        try:
            chunks = await self._rag_engine.recall_lessons(
                query=f"{task.title}: {task.description}",
                agent_role=self.role,
                top_k=top_k,
            )
        except Exception as exc:
            logger.warning(f"Lektionen konnten nicht abgerufen werden: {exc}")
            return ""
        if not chunks:
            return ""
        return "\n---\n".join(c.get("content", "") for c in chunks)

    async def think(self, task: Task, context: str | None = None) -> str:
        """
        Der Agent denkt über eine Aufgabe nach, unter Verwendung von
        RAG-Kontext, früheren Fehler-Lektionen + System-Prompt.

        Gibt die rohe LLM-Antwort zurück.
        """
        rag_context = await self.retrieve_context(
            query=f"{task.title}: {task.description}",
        )
        lessons = await self.recall_lessons(task)

        messages: list[Any] = [
            SystemMessage(content=self.system_prompt),
            SystemMessage(
                content=f"## Relevantes Wissen aus der Knowledge Base\n\n{rag_context}"
            ),
        ]
        if lessons:
            messages.append(
                SystemMessage(
                    content=(
                        "## ⚠️ Bekannte Fehler bei ähnlichen Aufgaben – vermeide sie!\n\n"
                        f"{lessons}"
                    )
                )
            )
        messages.append(
            HumanMessage(
                content=(
                    f"## Aufgabe\n\n"
                    f"**Titel:** {task.title}\n"
                    f"**Beschreibung:** {task.description}\n"
                    f"**Input-Daten:** {task.input_data}\n\n"
                    f"{'**Zusätzlicher Kontext:** ' + context if context else ''}\n\n"
                    f"Bitte analysiere die Aufgabe und führe sie aus. "
                    f"Liefere ein detailliertes, strukturiertes Ergebnis."
                )
            )
        )

        response = await robust_ainvoke(
            self.llm, messages, role=self.role.value, workflow_id=task.workflow_id
        )
        return response.content

    async def report_status(
        self,
        task: Task,
        state: TaskState,
        summary: str,
        details: str | None = None,
        artifacts: list[dict[str, Any]] | None = None,
        error: str | None = None,
        next_steps: list[str] | None = None,
        needs_review: bool = False,
    ) -> AgentStatus:
        """Einen Statusbericht erstellen und an den Orchestrator senden."""
        status = AgentStatus(
            agent_role=self.role,
            workflow_id=task.workflow_id,
            task_id=task.task_id,
            state=state,
            summary=summary,
            details=details,
            artifacts=artifacts or [],
            error=error,
            next_steps=next_steps or [],
            needs_review=needs_review,
        )

        self._status_tracker.record_status(status)

        # Bei Fehlern eine Lektion in die semantische DB schreiben, damit das
        # System aus diesem Fehler lernt und bei ähnlichen Aufgaben warnt.
        # Robust gekapselt: schlägt das RAG fehl (z.B. keine DB), bleibt der
        # Statusbericht trotzdem funktionsfähig.
        if state == TaskState.FAILED and error:
            try:
                await self._rag_engine.record_failure(
                    agent_role=self.role,
                    task_title=task.title,
                    task_description=task.description,
                    error=error,
                    workflow_id=task.workflow_id,
                    task_id=task.task_id,
                )
            except Exception as rec_exc:
                logger.warning(f"Fehler-Lektion konnte nicht gespeichert werden: {rec_exc}")

        await self._bus.send_status_update(
            sender=self.role,
            workflow_id=task.workflow_id,
            task_id=task.task_id,
            status=state.value,
            details=summary,
        )

        return status

    async def send_message(
        self,
        recipient: AgentRole,
        workflow_id: str,
        task_id: str,
        content: str,
        message_type: str = "general",
    ) -> None:
        """Eine Nachricht an einen anderen Agenten senden."""
        message = AgentMessage(
            sender_role=self.role,
            recipient_role=recipient,
            workflow_id=workflow_id,
            task_id=task_id,
            content=content,
            message_type=message_type,
        )
        await self._bus.send(message)

    async def share_with_team(
        self,
        workflow_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """
        Wissen mit allen anderen Agenten teilen, indem es ins RAG
        eingespielt wird. Andere Agenten finden es via schema-gefilterter Suche.

        Robust: Schlägt das Speichern fehl (z. B. DB nicht erreichbar), wird nur
        gewarnt – das Agenten-Ergebnis bleibt trotzdem erhalten.
        """
        try:
            await self._rag_engine.share_knowledge(
                from_role=self.role,
                to_role=self.role,
                content=content,
                metadata=metadata,
            )
        except Exception as exc:
            logger.warning(f"[{self.role.value}] Wissensaustausch fehlgeschlagen (degraded): {exc}")

    @staticmethod
    def _solution_summary(task: Task) -> str:
        """Kurzfassung des Ergebnisses aus output_data (für Erfolgs-Lektionen)."""
        for value in (task.output_data or {}).values():
            if isinstance(value, str) and len(value) > 20:
                return value[:600]
        return "(kein Ergebnisdetail verfügbar)"

    async def run(self, task: Task, context: str | None = None) -> Task:
        """Führt die Aufgabe mit automatischem Retry aus (Self-Healing-Schleife).

        Nach einem Fehlversuch ist die Lektion bereits gespeichert (via
        report_status); der nächste Versuch profitiert automatisch davon, weil
        think() die frische Lektion abruft und als Warnung einspeist. Gelingt
        die Aufgabe nach vorherigem Fehlversuch, wird ein positives Erfolgs-
        Muster gespeichert. Steuerung über settings.max_agent_retries.
        """
        attempts = max(1, settings.max_agent_retries)
        result = task
        for attempt in range(1, attempts + 1):
            result = await self.execute(task, context=context)
            if result.state != TaskState.FAILED:
                if attempt > 1:
                    try:
                        await self._rag_engine.record_success(
                            agent_role=self.role,
                            task_title=task.title,
                            task_description=task.description,
                            solution_summary=self._solution_summary(result),
                            attempts=attempt,
                            workflow_id=task.workflow_id,
                            task_id=task.task_id,
                        )
                    except Exception as exc:
                        logger.warning(f"Erfolgs-Lektion konnte nicht gespeichert werden: {exc}")
                return result
            if attempt < attempts:
                logger.info(
                    f"[{self.role.value}] Versuch {attempt}/{attempts} fehlgeschlagen "
                    f"-> Retry mit gelernter Lektion"
                )
        return result

    @abstractmethod
    async def execute(self, task: Task, context: str | None = None) -> Task:
        """Eine Aufgabe ausführen. Muss von jedem spezialisierten Agenten implementiert werden."""
        ...