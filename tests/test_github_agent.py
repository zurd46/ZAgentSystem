"""Tests für den GitHub-Agent und die Agent-Registry-Vollständigkeit."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.agents import AgentRegistry
from app.agents.github_agent import GitHubAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


@pytest.mark.asyncio
async def test_github_agent_role_and_capabilities() -> None:
    agent = GitHubAgent()
    assert agent.role == AgentRole.GITHUB
    assert len(agent._capabilities) >= 3
    assert "commit" in agent.system_prompt.lower()


@pytest.mark.asyncio
async def test_github_agent_execute_completes() -> None:
    agent = GitHubAgent()
    task = Task(
        workflow_id="wf",
        title="Commit- & PR-Entwürfe",
        description="Erstelle Commit-Messages und PR-Text",
        assigned_role=AgentRole.GITHUB,
    )
    with patch.object(agent, "think", new=AsyncMock(return_value="## Commits\n```\nfeat: x\n```")):
        with patch.object(agent, "_rag_engine") as mock_rag:
            mock_rag.query_for_agent = AsyncMock(return_value="Kontext")
            mock_rag.share_knowledge = AsyncMock(return_value=["id"])
            result = await agent.execute(task)
    assert result.state == TaskState.COMPLETED
    assert "github" in result.output_data


def test_registry_contains_every_role() -> None:
    """Jede Rolle im Enum muss einen registrierten Agenten haben."""
    AgentRegistry.initialize()
    for role in AgentRole:
        assert AgentRegistry.get_agent(role.value) is not None, f"Kein Agent für {role.value}"


def test_registry_includes_github() -> None:
    AgentRegistry.initialize()
    agent = AgentRegistry.get_agent("github")
    assert agent is not None
    assert agent.role == AgentRole.GITHUB
