"""Zentrale RAG Engine – Embedding, Vektor-Store, Retrieval."""

from __future__ import annotations

from typing import Any

from langchain.text_splitter import RecursiveCharacterTextSplitter
from loguru import logger

from app.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult
from app.rag.embedding import get_embedding_manager
from app.rag.retriever import Retriever


class RAGEngine:
    """
    Zentrale RAG Engine.

    Bietet:
    - Dokumenten-Ingestion (Chunking → Embedding → Speicherung)
    - Semantische + Metadaten-gefilterte Suche
    - Agenten-spezifischer Kontextabruf
    - Cross-Agent Knowledge Sharing
    """

    def __init__(self) -> None:
        self._embeddings = get_embedding_manager()
        self._vector_store = get_vector_store()
        self._retriever = Retriever()
        self._initialized = False

    async def initialize(self) -> None:
        """Alle RAG-Komponenten initialisieren."""
        if self._initialized:
            return

        self._embeddings.initialize()
        self._vector_store.initialize(embeddings=self._embeddings.model)
        self._initialized = True
        logger.info("  ✓ RAG Engine initialisiert")

    async def ingest_document(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
        document_id: str | None = None,
    ) -> list[str]:
        """
        Dokument in das RAG-System aufnehmen.

        Schritte:
        1. Text in Chunks teilen
        2. Embeddings generieren
        3. Im Vektor-Store speichern
        """
        if not self._initialized:
            await self.initialize()

        metadata = metadata or {}

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
        )

        chunks = text_splitter.split_text(content)
        logger.info(f"  Dokument in {len(chunks)} Chunks geteilt")

        metadatas = []
        chunk_ids = []

        doc_id = document_id or f"doc_{abs(hash(content[:100]))}"
        for i, chunk in enumerate(chunks):
            chunk_meta = {
                **metadata,
                "chunk_index": i,
                "chunk_id": f"{doc_id}_chunk_{i}",
                "document_id": doc_id,
            }
            metadatas.append(chunk_meta)
            chunk_ids.append(chunk_meta["chunk_id"])

        ids = await self._vector_store.add_documents(
            texts=chunks,
            metadatas=metadatas,
            ids=chunk_ids,
        )

        logger.info(f"  ✓ {len(ids)} Chunks in Vektor-Store gespeichert")
        return ids

    async def query(
        self,
        query: str,
        agent_role: AgentRole | None = None,
        filter_criteria: dict[str, Any] | None = None,
        top_k: int = 5,
    ) -> RAGResult:
        """Semantische Suche mit optionalen Metadaten-Filtern."""
        if not self._initialized:
            await self.initialize()

        rag_query = RAGQuery(
            query=query,
            agent_role=agent_role,
            filter_criteria=filter_criteria or {},
            top_k=top_k,
        )
        return await self._retriever.retrieve(rag_query)

    async def query_for_agent(
        self,
        query: str,
        agent_role: AgentRole,
        top_k: int = 5,
    ) -> str:
        """
        RAG-Kontext für einen Agenten abrufen.
        Dies ist die primäre Methode, die Agenten nutzen.
        """
        result = await self.query(query=query, agent_role=agent_role, top_k=top_k)

        if not result.chunks:
            return "No relevant context found in the knowledge base."

        parts = []
        for i, chunk in enumerate(result.chunks):
            source = chunk.metadata.get("source", "unknown")
            score = chunk.get("score", 0.0)
            parts.append(
                f"[Context {i + 1}] (source: {source}, relevance: {score:.2f})\n"
                f"{chunk.content}\n"
            )

        return "\n---\n".join(parts)

    async def share_knowledge(
        self,
        from_role: AgentRole,
        to_role: AgentRole,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> list[str]:
        """
        Cross-Agent-Knowledge-Sharing: Ein Agent teilt Wissen mit anderen
        via RAG, sodass es über schema-gefilterte Suche gefunden werden kann.
        """
        meta = {
            **(metadata or {}),
            "from_role": from_role.value,
            "to_role": to_role.value,
            "source": f"agent:{from_role.value}",
            "agent_role": to_role.value,
            "doc_type": "agent_communication",
        }
        return await self.ingest_document(content=content, metadata=meta)

    async def delete_document(self, document_id: str) -> None:
        """Dokument aus dem Vektor-Store löschen."""
        if not self._initialized:
            await self.initialize()
        await self._vector_store.delete_document(document_id)


# Globaler Singleton
_rag_engine_instance: RAGEngine | None = None


def get_rag_engine() -> RAGEngine:
    """Globale RAG Engine abrufen."""
    global _rag_engine_instance
    if _rag_engine_instance is None:
        _rag_engine_instance = RAGEngine()
    return _rag_engine_instance