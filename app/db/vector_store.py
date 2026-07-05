"""Vektor-Store mit PostgreSQL + pgvector für hybride Suche."""

from __future__ import annotations

from typing import Any

from langchain_postgres.vectorstores import PGVector
from loguru import logger

from app.config import settings


class VectorStore:
    """Vektor-Store Wrapper mit hybrider Suche (Vektor + Metadaten)."""

    def __init__(self, connection_string: str | None = None) -> None:
        self._connection_string = (
            connection_string or settings.database_url.replace("+psycopg2", "")
        )
        self._collection_name = "zagent_embeddings"
        self._embedding_function: Any = None
        self._vector_store: PGVector | None = None

    def initialize(self, embeddings: Any) -> None:
        """PGVector-Store mit Embedding-Funktion initialisieren."""
        self._embedding_function = embeddings
        self._vector_store = PGVector(
            embeddings=self._embedding_function,
            collection_name=self._collection_name,
            connection=self._connection_string,
            use_jsonb=True,
        )

    async def add_documents(
        self,
        texts: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
    ) -> list[str]:
        """Dokumente zum Vektor-Store hinzufügen."""
        if self._vector_store is None:
            raise RuntimeError("VectorStore nicht initialisiert.")
        return await self._vector_store.aadd_texts(
            texts=texts,
            metadatas=metadatas or [{}] * len(texts),
            ids=ids,
        )

    async def similarity_search(
        self,
        query: str,
        k: int = 5,
        filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, dict[str, Any], float]]:
        """Semantische Ähnlichkeitssuche mit optionalem Metadaten-Filter."""
        if self._vector_store is None:
            raise RuntimeError("VectorStore nicht initialisiert.")

        results = await self._vector_store.asimilarity_search_with_relevance_scores(
            query=query, k=k, filter=filter
        )

        return [(doc.page_content, doc.metadata, float(score)) for doc, score in results]

    async def delete_document(self, document_id: str) -> None:
        """Dokument aus dem Vektor-Store löschen."""
        if self._vector_store is None:
            raise RuntimeError("VectorStore nicht initialisiert.")
        await self._vector_store.adelete(ids=[document_id])


_vector_store_instance: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _vector_store_instance
    if _vector_store_instance is None:
        _vector_store_instance = VectorStore()
    return _vector_store_instance