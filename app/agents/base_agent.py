"""Base agent class that all specialized agents inherit from."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from loguru import logger

from app.communication.bus import get_communication_bus
from app.communication.status import get_status_tracker
from app.config import settings
from app.models.enums import AgentRole, TaskState
from app.models.schemas import AgentMessage, AgentStatus, Task
from app.rag.engine import get_rag_engine


class BaseAgent(ABC):
    """
    Abstract base agent with shared functionality:
    - RAG context retrieval
    - LLM invocation
    - Status reporting
    - Communication via bus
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
        """The system prompt that defines this agent's expertise and behavior."""
        ...

    @property
    def llm(self) -> BaseChatModel:
        """Lazy-initialized LLM instance."""
        if self._llm is None:
            self._llm = ChatOpenAI(
                model=settings.openai_model,
                temperature=settings.agent_temperature,
                max_tokens=settings.agent_max_tokens,
                openai_api_key=settings.openai_api_key,
            )
        return self._llm

    async def retrieve_context(
        self,
        query: str,
        top_k: int = 3,
        additional_filters: dict[str, Any] | None = None,
    ) -> str:
        """Retrieve relevant context from the RAG system."""
        return await self._rag_engine.query_for_agent(
            query=query,
            agent_role=self.role,
            top_k=top_k,
        )

    async def think(self, task: Task, context: str | None = None) -> str:
        """
        Have the agent reason about a task using RAG context + its system prompt.

        Returns the raw LLM response.
        """
        rag_context = await self.retrieve_context(
            query=f"{task.title}: {task.description}",
        )

        messages = [
            SystemMessage(content=self.system_prompt),
            SystemMessage(
                content=f"## Relevantes Wissen aus der Knowledge Base\n\n{rag_context}"
            ),
            HumanMessage(
                content=(
                    f"## Aufgabe\n\n"
                    f"**Titel:** {task.title}\n"
                    f"**Beschreibung:** {task.description}\n"
                    f"**Input-Daten:** {task.input_data}\n\n"
                    f"{'**Zusätzlicher Kontext:** ' + context if context else ''}\n\n"
                    f"Bitte analysiere die Aufgabe und führe sie aus. "
                    f"Liefere ein detailliertes Ergebnis."
                )
            ),
        ]

        response = await self.llm.ainvoke(messages)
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
        """Create and broadcast a status report for the orchestrator."""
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

        # Track locally
        self._status_tracker.record_status(status)

        # Notify orchestrator via bus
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
        """Send a message to another agent via the communication bus."""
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
        """Share knowledge with all other agents via RAG."""
        await self._rag_engine.share_knowledge(
            from_role=self.role,
            to_role=self.role,  # stored with this role for filtering
            content=content,
            metadata=metadata,
        )

    @abstractmethod
    async def execute(self, task: Task, context: str | None = None) -> Task:
        """Execute a task. Must be implemented by each agent."""
        ...