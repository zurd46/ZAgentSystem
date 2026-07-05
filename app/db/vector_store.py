"""Vektor-Store mit PostgreSQL + pgvector.

Nutzt das SYNCHRONE langchain-postgres PGVector (psycopg2) und lagert die
Aufrufe in einen Thread aus (``asyncio.to_thread``). Das ist plattform-
unabhängig robust – insbesondere auf Windows, wo psycopg3-async mit dem
ProactorEventLoop nicht funktioniert und mit dem Selector-Loop zu
Verbindungs-Timeouts neigt. Der Event-Loop bleibt dabei responsiv, weil die
blockierenden DB-Aufrufe im Threadpool laufen.
"""

from __future__ import annotations

import asyncio
from typing import Any

from langchain_postgres.vectorstores import PGVector
from loguru import logger

from app.config import settings


class VectorStore:
    def __init__(self, connection_string: str | None = None) -> None:
        # Synchroner Treiber (psycopg2) für maximale Robustheit. Etwaigen
        # async-Treiber aus der URL entfernen und auf psycopg2 normalisieren.
        url = connection_string or settings.database_url
        url = url.replace("+psycopg2", "").replace("+psycopg", "")
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        self._conn = url
        self._collection = "zagent_embeddings"
        self._ef: Any = None
        self._store: PGVector | None = None

    def initialize(self, embeddings: Any) -> None:
        self._ef = embeddings
        # async_mode=False -> synchroner Engine (psycopg2). Aufrufe unten laufen
        # via asyncio.to_thread, damit sie den Event-Loop nicht blockieren.
        self._store = PGVector(
            embeddings=self._ef,
            collection_name=self._collection,
            connection=self._conn,
            use_jsonb=True,
            async_mode=False,
        )
        logger.info(f"  Vector Store: {self._collection}")

    async def add_documents(
        self,
        texts: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
    ) -> list[str]:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        return await asyncio.to_thread(
            self._store.add_texts,
            texts=texts,
            metadatas=metadatas or [{}] * len(texts),
            ids=ids,
        )

    async def similarity_search(
        self, query: str, k: int = 5, filter: dict[str, Any] | None = None
    ) -> list[tuple[str, dict[str, Any], float]]:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        results = await asyncio.to_thread(
            self._store.similarity_search_with_relevance_scores,
            query=query,
            k=k,
            filter=filter,
        )
        return [(doc.page_content, doc.metadata, float(score)) for doc, score in results]

    async def delete_document(self, document_id: str) -> None:
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        await asyncio.to_thread(self._store.delete, ids=[document_id])


_vs_instance: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _vs_instance
    if _vs_instance is None:
        _vs_instance = VectorStore()
    return _vs_instance
