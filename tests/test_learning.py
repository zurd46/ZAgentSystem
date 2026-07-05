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


# ── Auto-Retry · positive Lektionen · Aggregation · list_lessons ──


@pytest.mark.asyncio
async def test_run_retries_and_records_success() -> None:
    """run(): scheitert Versuch 1, folgt ein Retry; klappt er, wird ein Erfolgs-Muster gespeichert."""
    agent = BackendAgent()
    agent._rag_engine = AsyncMock()

    failed = _task()
    failed.state = TaskState.FAILED
    ok = _task()
    ok.state = TaskState.COMPLETED
    ok.output_data = {"backend": "Lösung, die nach dem Retry funktioniert hat."}

    with patch.object(agent, "execute", new=AsyncMock(side_effect=[failed, ok])) as ex:
        result = await agent.run(_task())

    assert result.state == TaskState.COMPLETED
    assert ex.await_count == 2
    agent._rag_engine.record_success.assert_awaited_once()
    assert agent._rag_engine.record_success.await_args.kwargs["attempts"] == 2


@pytest.mark.asyncio
async def test_run_exhausts_retries_without_success_lesson() -> None:
    """Bleibt der Fehler, wird bis max_agent_retries wiederholt und kein Erfolg gespeichert."""
    from app.config import settings

    agent = BackendAgent()
    agent._rag_engine = AsyncMock()
    failed = _task()
    failed.state = TaskState.FAILED

    with patch.object(agent, "execute", new=AsyncMock(return_value=failed)) as ex:
        result = await agent.run(_task())

    assert result.state == TaskState.FAILED
    assert ex.await_count == max(1, settings.max_agent_retries)
    agent._rag_engine.record_success.assert_not_awaited()


@pytest.mark.asyncio
async def test_repeated_failure_is_aggregated() -> None:
    """Gleicher Fehler mehrfach -> ein Eintrag (gleiche doc_id) mit Häufigkeitszähler."""
    from app.rag.engine import RAGEngine

    eng = RAGEngine()
    eng._initialized = True
    eng.ingest_document = AsyncMock(return_value=["id"])

    for _ in range(3):
        await eng.record_failure(
            agent_role=AgentRole.BACKEND,
            task_title="Login-API",
            task_description="JWT",
            error="Timeout beim DB-Connect",
        )

    calls = eng.ingest_document.await_args_list
    assert len(calls) == 3
    # Dedup: identischer Fehler -> stabile, gleiche document_id (Upsert)
    doc_ids = {c.kwargs["document_id"] for c in calls}
    assert len(doc_ids) == 1
    # Aggregation: Häufigkeit hochgezählt
    assert "1x aufgetreten" in calls[0].kwargs["content"]
    assert "3x aufgetreten" in calls[2].kwargs["content"]


@pytest.mark.asyncio
async def test_list_lessons_builds_filtered_query() -> None:
    """list_lessons filtert nach doc_type=lesson (+ optional outcome/rolle)."""
    from app.models.schemas import RAGResult
    from app.rag.engine import RAGEngine

    eng = RAGEngine()
    eng._initialized = True
    captured: dict = {}

    async def fake_retrieve(q):
        captured["q"] = q
        return RAGResult(
            query=q.query,
            chunks=[{"content": "x", "metadata": {}, "score": 1.0}],
            total_found=1,
            execution_time_ms=1.0,
        )

    eng._retriever = types.SimpleNamespace(retrieve=fake_retrieve)

    out = await eng.list_lessons(agent_role=AgentRole.BACKEND, outcome="failure")

    assert len(out) == 1
    assert captured["q"].filter_criteria["doc_type"] == "lesson"
    assert captured["q"].filter_criteria["outcome"] == "failure"
    assert captured["q"].agent_role == AgentRole.BACKEND
