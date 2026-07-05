"""Vektor-Store mit PostgreSQL + pgvector."""

from __future__ import annotations

from typing import Any

from langchain_postgres.vectorstores import PGVector
from loguru import logger

from app.config import settings


class VectorStore:
    def __init__(self, connection_string: str | None = None) -> None:
        # langchain-postgres nutzt async (aadd_texts/asimilarity_search) und braucht
        # daher psycopg3 (async-fähig). psycopg2 erzeugt nur einen Sync-Engine ->
        # "_async_engine not found". Verbindungs-URL auf +psycopg (v3) normalisieren.
        url = connection_string or settings.database_url
        url = url.replace("+psycopg2", "+psycopg")
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        self._conn = url
        self._collection = "zagent_embeddings"
        self._ef: Any = None
        self._store: PGVector | None = None

    def initialize(self, embeddings: Any) -> None:
        self._ef = embeddings
        # async_mode=True + psycopg3-URL -> langchain-postgres legt den Async-Engine
        # an, den aadd_texts/asimilarity_search benötigen.
        self._store = PGVector(
            embeddings=self._ef,
            collection_name=self._collection,
            connection=self._conn,
            use_jsonb=True,
            async_mode=True,
        )
        logger.info(f"  Vector Store: {self._collection}")

    async def add_documents(self, texts: list[str], metadatas: list[dict[str, Any]] | None = None, ids: list[str] | None = None) -> list[str]:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        return await self._store.aadd_texts(texts=texts, metadatas=metadatas or [{}]*len(texts), ids=ids)

    async def similarity_search(self, query: str, k: int = 5, filter: dict[str, Any] | None = None) -> list[tuple[str, dict[str, Any], float]]:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        results = await self._store.asimilarity_search_with_relevance_scores(query=query, k=k, filter=filter)
        return [(doc.page_content, doc.metadata, float(score)) for doc, score in results]

    async def delete_document(self, document_id: str) -> None:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        await self._store.adelete(ids=[document_id])


_vs_instance: VectorStore | None = None

def get_vector_store() -> VectorStore:
    global _vs_instance
    if _vs_instance is None:
        _vs_instance = VectorStore()
    return _vs_instance