"""Retriever – Schema-bewusste Suche mit Metadaten-Filterung und Scoring."""

from __future__ import annotations

import time
from typing import Any

from app.config import TOP_K
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult


class Retriever:
    def __init__(self) -> None:
        self._vs = get_vector_store()

    async def retrieve(self, query: RAGQuery) -> RAGResult:
        start = time.time()
        filters: dict[str, Any] = {}
        if query.agent_role:
            filters["agent_role"] = query.agent_role.value
        filters.update(query.filter_criteria)

        results = await self._vs.similarity_search(query=query.query, k=query.top_k or TOP_K, filter=filters or None)
        filtered = [(c, m, s) for c, m, s in results if s >= query.min_score]

        seen: set[int] = set()
        chunks = []
        for content, meta, score in filtered:
            h = hash(content[:200])
            if h not in seen:
                seen.add(h)
                chunks.append({"chunk_id": meta.get("chunk_id",""), "document_id": meta.get("document_id",""), "content": content, "metadata": meta, "score": score})

        elapsed = (time.time() - start) * 1000
        return RAGResult(query=query.query, chunks=chunks, total_found=len(chunks), execution_time_ms=elapsed)

    async def retrieve_for_agent(self, query: str, agent_role: AgentRole, top_k: int = 5) -> RAGResult:
        return await self.retrieve(RAGQuery(query=query, agent_role=agent_role, top_k=top_k))