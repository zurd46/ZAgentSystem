"""Retriever – Schema-bewusste Metadaten-Filterung und Scoring."""

from __future__ import annotations

import time
from typing import Any

from loguru import logger

from app.config import TOP_K
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult


class Retriever:
    """
    Intelligent Retriever mit:
    - Schema-bewusster Metadaten-Filterung (agent_role, doc_type, tags)
    - Score-Thresholding
    - Deduplizierung
    """

    def __init__(self) -> None:
        self._vector_store = get_vector_store()

    async def retrieve(self, query: RAGQuery) -> RAGResult:
        """RAG-Query ausführen und strukturierte Ergebnisse liefern."""
        start = time.time()

        filter_criteria: dict[str, Any] = {}
        if query.agent_role:
            filter_criteria["agent_role"] = query.agent_role.value
        filter_criteria.update(query.filter_criteria)

        results = await self._vector_store.similarity_search(
            query=query.query,
            k=query.top_k or TOP_K,
            filter=filter_criteria or None,
        )

        # Score-Threshold
        filtered = [
            (content, meta, score)
            for content, meta, score in results
            if score >= query.min_score
        ]

        # Deduplizierung
        seen: set[int] = set()
        unique: list[tuple[str, dict[str, Any], float]] = []
        for content, meta, score in filtered:
            h = hash(content[:200])
            if h not in seen:
                seen.add(h)
                unique.append((content, meta, score))

        chunks = []
        for content, meta, score in unique:
            chunks.append(
                {
                    "chunk_id": meta.get("chunk_id", ""),
                    "document_id": meta.get("document_id", ""),
                    "content": content,
                    "metadata": meta,
                    "score": score,
                }
            )

        elapsed = (time.time() - start) * 1000
        logger.debug(
            f"Retrieved {len(chunks)} chunks in {elapsed:.1f}ms "
            f"for: {query.query[:50]}..."
        )

        return RAGResult(
            query=query.query,
            chunks=chunks,  # type: ignore
            total_found=len(chunks),
            execution_time_ms=elapsed,
        )

    async def retrieve_for_agent(
        self,
        query: str,
        agent_role: AgentRole,
        top_k: int = 5,
    ) -> RAGResult:
        """Kontext spezifisch für einen Agenten abrufen."""
        rag_query = RAGQuery(query=query, agent_role=agent_role, top_k=top_k)
        return await self.retrieve(rag_query)