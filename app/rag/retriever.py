"""Advanced retriever with schema-aware metadata filtering and scoring."""

from __future__ import annotations

from typing import Any

from loguru import logger

from app.config import TOP_K
from app.db.vector_store import get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult


class Retriever:
    """
    Intelligent retriever that enriches vector search with:
    - Schema-aware metadata filtering (agent_role, doc_type, tags)
    - Score thresholding
    - Result deduplication
    - Query expansion hints
    """

    def __init__(self) -> None:
        self._vector_store = get_vector_store()

    async def retrieve(self, query: RAGQuery) -> RAGResult:
        """Execute a RAG query and return structured results."""
        import time

        start = time.time()

        filter_criteria: dict[str, Any] = {}

        # Schema-aware filter: restrict by agent_role if specified
        if query.agent_role:
            filter_criteria["agent_role"] = query.agent_role.value

        # Apply additional filter criteria
        filter_criteria.update(query.filter_criteria)

        results = await self._vector_store.similarity_search(
            query=query.query,
            k=query.top_k or TOP_K,
            filter=filter_criteria or None,
        )

        # Filter by minimum score
        filtered = [
            (content, meta, score)
            for content, meta, score in results
            if score >= query.min_score
        ]

        # Deduplicate by content hash
        seen: set[int] = set()
        unique_results: list[tuple[str, dict[str, Any], float]] = []
        for content, meta, score in filtered:
            content_hash = hash(content[:200])
            if content_hash not in seen:
                seen.add(content_hash)
                unique_results.append((content, meta, score))

        chunks = []
        for content, meta, score in unique_results:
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

        logger.info(
            f"Retrieved {len(chunks)} chunks (from {len(results)} raw) "
            f"in {elapsed:.1f}ms for query: {query.query[:60]}..."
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
        """Convenience method: retrieve context specifically for an agent role."""
        rag_query = RAGQuery(
            query=query,
            agent_role=agent_role,
            top_k=top_k,
        )
        return await self.retrieve(rag_query)