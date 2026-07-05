"""Tests für das Lernen aus Fehlern (Failure-Memory / Reflexion via RAG)."""

from __future__ import annotations

import types
from unittest.mock import AsyncMock, patch

import pytest

from app.agents.backend_agent import BackendAgent
from app.models.enums import AgentRole, TaskState
from app.models.schemas import Task


def _task() -> Task:
    return Task(
        workflow_id="wf1",
        title="Login-API",
        description="JWT-basierte Authentifizierung",
        assigned_role=AgentRole.BACKEND,
    )


@pytest.mark.asyncio
async def test_failure_records_lesson() -> None:
    """Schlägt ein Task fehl, muss eine Lektion in die semantische DB geschrieben werden."""
    agent = BackendAgent()
    agent._rag_engine = AsyncMock()

    # think() wirft -> execute läuft in den Fehlerpfad
    with patch.object(agent, "think", new=AsyncMock(side_effect=RuntimeError("DB nicht erreichbar"))):
        result = await agent.execute(_task())

    assert result.state == TaskState.FAILED
    agent._rag_engine.record_failure.assert_awaited_once()
    kwargs = agent._rag_engine.record_failure.await_args.kwargs
    assert kwargs["agent_role"] == AgentRole.BACKEND
    assert kwargs["task_title"] == "Login-API"
    assert "DB nicht erreichbar" in kwargs["error"]


@pytest.mark.asyncio
async def test_success_records_no_lesson() -> None:
    """Erfolgreiche Tasks dürfen KEINE Fehler-Lektion erzeugen."""
    agent = BackendAgent()
    agent._rag_engine = AsyncMock()

    with patch.object(agent, "think", new=AsyncMock(return_value="Fertiges Ergebnis")):
        result = await agent.execute(_task())

    assert result.state == TaskState.COMPLETED
    agent._rag_engine.record_failure.assert_not_awaited()


@pytest.mark.asyncio
async def test_recall_injects_lessons_into_prompt() -> None:
    """Abgerufene Lektionen müssen als Warnung in den LLM-Prompt gelangen."""
    agent = BackendAgent()
    agent._rag_engine = AsyncMock()
    agent._rag_engine.query_for_agent = AsyncMock(return_value="Vorhandenes Wissen")
    agent._rag_engine.recall_lessons = AsyncMock(
        return_value=[
            {
                "content": "# Fehler-Lektion (backend)\nBei 'Login-API' trat ein Timeout auf.",
                "metadata": {},
                "score": 0.82,
            }
        ]
    )

    captured: dict = {}

    async def fake_ainvoke(messages):
        captured["messages"] = messages
        return types.SimpleNamespace(content="Ergebnis")

    agent._llm = types.SimpleNamespace(ainvoke=fake_ainvoke)

    out = await agent.think(_task())

    texts = [m.content for m in captured["messages"]]
    assert any("Bekannte Fehler" in t for t in texts), "Lektions-Warnblock fehlt im Prompt"
    assert any("Timeout" in t for t in texts), "Konkrete Lektion fehlt im Prompt"
    assert out == "Ergebnis"


@pytest.mark.asyncio
async def test_recall_is_resilient() -> None:
    """Ein RAG-Fehler beim Abruf darf das Denken nicht blockieren (leerer String)."""
    agent = BackendAgent()
    agent._rag_engine = AsyncMock()
    agent._rag_engine.recall_lessons = AsyncMock(side_effect=RuntimeError("kein Vektor-Store"))

    lessons = await agent.recall_lessons(_task())
    assert lessons == ""
