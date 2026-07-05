"""Tests für Agenten."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.agents.requirements_agent import RequirementsAgent
from app.agents.architect_agent import ArchitectAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


@pytest.mark.asyncio
async def test_requirements_agent_role() -> None:
    agent = RequirementsAgent()
    assert agent.role == AgentRole.REQUIREMENTS
    assert len(agent._capabilities) > 0


@pytest.mark.asyncio
async def test_architect_agent_role() -> None:
    agent = ArchitectAgent()
    assert agent.role == AgentRole.ARCHITECT


@pytest.mark.asyncio
async def test_agent_execute() -> None:
    agent = RequirementsAgent()
    task = Task(
        workflow_id="test",
        title="Test",
        description="Test",
        assigned_role=AgentRole.REQUIREMENTS,
    )

    with patch.object(agent, "think", new=AsyncMock(return_value="Ergebnis")):
        with patch.object(agent, "_rag_engine") as mock_rag:
            mock_rag.query_for_agent = AsyncMock(return_value="Kontext")
            mock_rag.share_knowledge = AsyncMock(return_value=["id1"])
            result = await agent.execute(task)
            assert result.state == TaskState.COMPLETED


@pytest.mark.asyncio
async def test_retrieve_context_passes_filters() -> None:
    """Test: additional_filters werden an RAG-Engine weitergereicht (nicht ignoriert)."""
    agent = RequirementsAgent()
    with patch.object(agent, "_rag_engine") as mock_rag:
        mock_rag.query_for_agent = AsyncMock(return_value="Kontext")
        await agent.retrieve_context(
            query="test",
            additional_filters={"doc_type": "requirements"},
        )
        mock_rag.query_for_agent.assert_called_once()
        call_kwargs = mock_rag.query_for_agent.call_args
        # filter_criteria muss übergeben werden
        assert call_kwargs.kwargs.get("filter_criteria") == {"doc_type": "requirements"}