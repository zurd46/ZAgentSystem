"""Retriever – Schema-bewusste Suche mit Metadaten-Filterung und Scoring."""

from __future__ import annotations

import time
from typing import Any

from app.config import TOP_K
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult


class Retriever:
    """Intelligent Retriever mit Schema-Filterung, Score-Threshold und Deduplizierung."""

    def __init__(self) -> None:
        self._vs = get_vector_store()

    async def retrieve(self, query: RAGQuery) -> RAGResult:
        """RAG-Query ausführen und strukturierte Ergebnisse liefern."""
        start = time.time()

        filters: dict[str, Any] = {}
        if query.agent_role:
            filters["agent_role"] = query.agent_role.value
        filters.update(query.filter_criteria)

        results = await self._vs.similarity_search(
            query=query.query,
            k=query.top_k or TOP_K,
            filter=filters or None,
        )

        # Score-Threshold (0.0 = kein Filter, nützlich für nicht-OpenAI-Stores)
        if query.min_score > 0.0:
            filtered = [(c, m, s) for c, m, s in results if s >= query.min_score]
        else:
            filtered = results

        # Deduplizierung
        seen: set[int] = set()
        chunks: list[dict[str, Any]] = []
        for content, meta, score in filtered:
            h = hash(content[:200])
            if h not in seen:
                seen.add(h)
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
        return RAGResult(
            query=query.query,
            chunks=chunks,
            total_found=len(chunks),
            execution_time_ms=elapsed,
        )

    async def retrieve_for_agent(
        self, query: str, agent_role: AgentRole, top_k: int = 5
    ) -> RAGResult:
        """Kontext spezifisch für einen Agenten abrufen."""
        return await self.retrieve(
            RAGQuery(query=query, agent_role=agent_role, top_k=top_k)
        )