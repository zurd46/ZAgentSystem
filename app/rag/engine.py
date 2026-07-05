"""Zentrale RAG Engine – Chunking, Embedding, Retrieval, Knowledge Sharing."""

from __future__ import annotations

from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from loguru import logger

from app.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult
from app.rag.embedding import get_embedding_manager
from app.rag.retriever import Retriever


class RAGEngine:
    def __init__(self) -> None:
        self._embeddings = get_embedding_manager()
        self._vector_store = get_vector_store()
        self._retriever = Retriever()
        self._initialized = False
        # Häufigkeitszähler für Dedup/Aggregation wiederkehrender Fehler.
        self._failure_counts: dict[str, int] = {}

    async def initialize(self) -> None:
        if self._initialized:
            return
        self._embeddings.initialize()
        self._vector_store.initialize(embeddings=self._embeddings.model)
        self._initialized = True
        logger.info("  ✓ RAG Engine ready")

    async def ingest_document(self, content: str, metadata: dict[str, Any] | None = None, document_id: str | None = None) -> list[str]:
        if not self._initialized:
            await self.initialize()
        metadata = metadata or {}
        splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        chunks = splitter.split_text(content)
        doc_id = document_id or f"doc_{abs(hash(content[:100]))}"
        metadatas = [{**metadata, "chunk_index": i, "chunk_id": f"{doc_id}_chunk_{i}", "document_id": doc_id} for i in range(len(chunks))]
        ids = await self._vector_store.add_documents(texts=chunks, metadatas=metadatas, ids=[m["chunk_id"] for m in metadatas])
        logger.info(f"  ✓ {len(ids)} Chunks ingested")
        return ids

    async def query(self, query: str, agent_role: AgentRole | None = None, filter_criteria: dict[str, Any] | None = None, top_k: int = 5) -> RAGResult:
        if not self._initialized:
            await self.initialize()
        return await self._retriever.retrieve(RAGQuery(query=query, agent_role=agent_role, filter_criteria=filter_criteria or {}, top_k=top_k))

    async def query_for_agent(self, query: str, agent_role: AgentRole, top_k: int = 5) -> str:
        result = await self.query(query=query, agent_role=agent_role, top_k=top_k)
        if not result.chunks:
            return "No relevant context found in the knowledge base."
        parts = [
            f"[Context {i+1}] "
            f"(source: {c.get('metadata', {}).get('source', '?')}, "
            f"score: {c.get('score', 0.0):.2f})\n{c.get('content', '')}"
            for i, c in enumerate(result.chunks)
        ]
        return "\n---\n".join(parts)

    async def share_knowledge(self, from_role: AgentRole, to_role: AgentRole, content: str, metadata: dict[str, Any] | None = None) -> list[str]:
        meta = {**(metadata or {}), "from_role": from_role.value, "to_role": to_role.value, "source": f"agent:{from_role.value}", "agent_role": to_role.value, "doc_type": "agent_communication"}
        return await self.ingest_document(content=content, metadata=meta)

    @staticmethod
    def _lesson_signature(agent_role: AgentRole, task_title: str, error: str) -> str:
        """Grobe Signatur zur Dedup wiederkehrender Fehler (rolle|aufgabe|fehler)."""
        sig = (error or "")[:120].strip().lower()
        return f"{agent_role.value}|{task_title.strip().lower()}|{sig}"

    async def record_failure(
        self,
        agent_role: AgentRole,
        task_title: str,
        task_description: str,
        error: str,
        error_type: str = "Laufzeitfehler",
        workflow_id: str | None = None,
        task_id: str | None = None,
    ) -> list[str]:
        """Einen Fehler als durchsuchbare 'Lektion' in die semantische DB schreiben.

        Dedup + Aggregation: Wiederkehrende, gleichartige Fehler landen unter
        derselben stabilen document_id (Upsert) und tragen einen Häufigkeits-
        zähler -> ein starkes Signal statt vieler Einzeleinträge. So lernt das
        System über Läufe hinweg und gewichtet häufige Fehler stärker.
        """
        sig = self._lesson_signature(agent_role, task_title, error)
        self._failure_counts[sig] = self._failure_counts.get(sig, 0) + 1
        occurrences = self._failure_counts[sig]

        lesson = (
            f"# Fehler-Lektion ({agent_role.value})\n\n"
            f"**Aufgabe:** {task_title}\n"
            f"**Kontext:** {task_description}\n"
            f"**Fehlertyp:** {error_type}\n"
            f"**Fehlermeldung:** {error}\n"
            f"**Häufigkeit:** {occurrences}x aufgetreten\n\n"
            f"**Lektion:** Bei der Aufgabe „{task_title}“ trat ein {error_type} auf: "
            f"{error}. Prüfe bei ähnlichen Aufgaben die relevanten Voraussetzungen "
            f"und Eingaben, um diesen Fehler zu vermeiden."
        )
        meta = {
            "doc_type": "lesson",
            "outcome": "failure",
            "agent_role": agent_role.value,
            "source": f"failure:{agent_role.value}",
            "error_type": error_type,
            "task_title": task_title,
            "occurrences": occurrences,
            "workflow_id": workflow_id or "",
            "task_id": task_id or "",
        }
        doc_id = f"lesson_fail_{abs(hash(sig))}"
        logger.info(f"  ⚠ Fehler-Lektion ({occurrences}x): {agent_role.value} / {task_title}")
        return await self.ingest_document(content=lesson, metadata=meta, document_id=doc_id)

    async def record_success(
        self,
        agent_role: AgentRole,
        task_title: str,
        task_description: str,
        solution_summary: str,
        attempts: int = 1,
        workflow_id: str | None = None,
        task_id: str | None = None,
    ) -> list[str]:
        """Ein erfolgreiches Vorgehen (v.a. nach vorherigem Fehler) als positive
        'Best-Practice'-Lektion speichern -> nicht nur Fehler vermeiden, sondern
        bewährte Lösungen nachahmen.
        """
        lesson = (
            f"# Erfolgs-Muster ({agent_role.value})\n\n"
            f"**Aufgabe:** {task_title}\n"
            f"**Kontext:** {task_description}\n"
            f"**Nach {attempts} Versuch(en) erfolgreich.**\n\n"
            f"**Bewährtes Vorgehen:** {solution_summary}"
        )
        meta = {
            "doc_type": "lesson",
            "outcome": "success",
            "agent_role": agent_role.value,
            "source": f"success:{agent_role.value}",
            "task_title": task_title,
            "attempts": attempts,
            "workflow_id": workflow_id or "",
            "task_id": task_id or "",
        }
        doc_id = f"lesson_ok_{abs(hash((agent_role.value, task_title.strip().lower())))}"
        logger.info(f"  ✓ Erfolgs-Lektion gespeichert: {agent_role.value} / {task_title}")
        return await self.ingest_document(content=lesson, metadata=meta, document_id=doc_id)

    async def recall_lessons(
        self,
        query: str,
        agent_role: AgentRole,
        top_k: int = 3,
        min_score: float = 0.5,
    ) -> list[dict[str, Any]]:
        """Frühere Lektionen (Fehler UND Erfolgs-Muster) abrufen, die semantisch
        zur Anfrage passen. Rollen-gefiltert + doc_type='lesson'. Ein etwas
        niedrigerer min_score erhöht den Recall.
        """
        if not self._initialized:
            await self.initialize()
        rag_query = RAGQuery(
            query=query,
            agent_role=agent_role,
            filter_criteria={"doc_type": "lesson"},
            top_k=top_k,
            min_score=min_score,
        )
        result = await self._retriever.retrieve(rag_query)
        return result.chunks

    async def list_lessons(
        self,
        agent_role: AgentRole | None = None,
        outcome: str | None = None,
        query: str = "Fehler Lektion Aufgabe Ergebnis Vorgehen",
        top_k: int = 50,
    ) -> list[dict[str, Any]]:
        """Alle gespeicherten Lektionen auflisten (Einsicht/Dashboard).

        Der Vektor-Store bietet keine reine Scan-Operation, daher eine breite
        semantische Abfrage mit min_score=0. Optional nach Rolle/Outcome gefiltert.
        """
        if not self._initialized:
            await self.initialize()
        filters: dict[str, Any] = {"doc_type": "lesson"}
        if outcome:
            filters["outcome"] = outcome
        rag_query = RAGQuery(
            query=query,
            agent_role=agent_role,
            filter_criteria=filters,
            top_k=min(max(1, top_k), 50),  # RAGQuery.top_k ist auf 50 begrenzt
            min_score=0.0,
        )
        result = await self._retriever.retrieve(rag_query)
        return result.chunks

    async def delete_document(self, document_id: str) -> None:
        if not self._initialized:
            await self.initialize()
        await self._vector_store.delete_document(document_id)


_engine_instance: RAGEngine | None = None

def get_rag_engine() -> RAGEngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = RAGEngine()
    return _engine_instance