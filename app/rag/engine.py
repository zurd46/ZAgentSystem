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
    """Zentrale RAG Engine mit Chunking, Embedding, Retrieval und Knowledge Sharing."""

    def __init__(self) -> None:
        self._embeddings = get_embedding_manager()
        self._vector_store = get_vector_store()
        self._retriever = Retriever()
        self._initialized = False

    async def initialize(self) -> None:
        """Alle RAG-Komponenten initialisieren (idempotent)."""
        if self._initialized:
            return
        self._embeddings.initialize()
        self._vector_store.initialize(embeddings=self._embeddings.model)
        self._initialized = True
        logger.info("  ✓ RAG Engine ready")

    async def ingest_document(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
        document_id: str | None = None,
    ) -> list[str]:
        """Dokument chunken, embedden und im Vektor-Store speichern."""
        if not self._initialized:
            await self.initialize()
        metadata = metadata or {}
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
        )
        chunks = splitter.split_text(content)
        doc_id = document_id or f"doc_{abs(hash(content[:100]))}"
        metadatas = [
            {
                **metadata,
                "chunk_index": i,
                "chunk_id": f"{doc_id}_chunk_{i}",
                "document_id": doc_id,
            }
            for i in range(len(chunks))
        ]
        ids = await self._vector_store.add_documents(
            texts=chunks,
            metadatas=metadatas,
            ids=[m["chunk_id"] for m in metadatas],
        )
        logger.info(f"  ✓ {len(ids)} Chunks ingested (doc={doc_id})")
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
        return await self._retriever.retrieve(
            RAGQuery(
                query=query,
                agent_role=agent_role,
                filter_criteria=filter_criteria or {},
                top_k=top_k,
            )
        )

    async def query_for_agent(
        self,
        query: str,
        agent_role: AgentRole,
        top_k: int = 5,
        filter_criteria: dict[str, Any] | None = None,
    ) -> str:
        """RAG-Kontext für einen Agenten abrufen (formatiert als String)."""
        result = await self.query(
            query=query,
            agent_role=agent_role,
            filter_criteria=filter_criteria,
            top_k=top_k,
        )
        if not result.chunks:
            return "No relevant context found in the knowledge base."
        parts = [
            f"[Context {i + 1}] "
            f"(source: {c.get('metadata', {}).get('source', '?')}, "
            f"score: {c.get('score', 0.0):.2f})\n{c.get('content', '')}"
            for i, c in enumerate(result.chunks)
        ]
        return "\n---\n".join(parts)

    async def share_knowledge(
        self,
        from_role: AgentRole,
        to_role: AgentRole,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> list[str]:
        """Cross-Agent Knowledge Sharing via RAG."""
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

    async def list_documents(self) -> list[dict[str, Any]]:
        """Alle Dokumente im Vektor-Store auflisten (Metadaten-Übersicht)."""
        if not self._initialized:
            await self.initialize()
        return await self._vector_store.list_documents()


_engine_instance: RAGEngine | None = None


def get_rag_engine() -> RAGEngine:
    """Globale RAG Engine abrufen (Singleton)."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = RAGEngine()
    return _engine_instance