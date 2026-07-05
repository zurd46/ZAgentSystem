"""Vektor-Store mit PostgreSQL + pgvector für hybride Suche."""

from __future__ import annotations

from typing import Any

from langchain_postgres.vectorstores import PGVector
from loguru import logger

from app.config import settings


class VectorStore:
    """Vektor-Store Wrapper mit hybrider Suche (Vektor + Metadaten)."""

    def __init__(self, connection_string: str | None = None) -> None:
        self._conn = (
            connection_string
            or settings.database_url.replace("+psycopg2", "")
        )
        self._collection = "zagent_embeddings"
        self._ef: Any = None
        self._store: PGVector | None = None

    def initialize(self, embeddings: Any) -> None:
        """PGVector-Store mit Embedding-Funktion initialisieren."""
        self._ef = embeddings
        self._store = PGVector(
            embeddings=self._ef,
            collection_name=self._collection,
            connection=self._conn,
            use_jsonb=True,
        )
        logger.info(f"  Vector Store: {self._collection}")

    async def add_documents(
        self,
        texts: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
    ) -> list[str]:
        """Dokumente zum Vektor-Store hinzufügen."""
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        return await self._store.aadd_texts(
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
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        results = await self._store.asimilarity_search_with_relevance_scores(
            query=query, k=k, filter=filter
        )
        return [
            (doc.page_content, doc.metadata, float(score)) for doc, score in results
        ]

    async def delete_document(self, document_id: str) -> None:
        """Dokument (alle Chunks) aus dem Vektor-Store löschen."""
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")
        await self._store.adelete(ids=[document_id])

    async def list_documents(self) -> list[dict[str, Any]]:
        """
        Alle eindeutigen Dokumente im Store auflisten.
        Nutzt die interne PGVector-Tabelle, um Metadaten zu aggregieren.
        """
        if self._store is None:
            raise RuntimeError("VectorStore not initialized")

        from sqlalchemy import create_engine, text

        engine = create_engine(self._conn)
        try:
            with engine.connect() as conn:
                # PGVector speichert in der Tabelle langchain_pg_collection
                # und langchain_pg_embedding. Wir lesen die Metadaten aus.
                result = conn.execute(
                    text(
                        """
                        SELECT DISTINCT
                            cmetadata->>'document_id' AS document_id,
                            cmetadata->>'source' AS source,
                            cmetadata->>'doc_type' AS doc_type,
                            cmetadata->>'agent_role' AS agent_role,
                            COUNT(*) AS chunk_count
                        FROM langchain_pg_embedding
                        WHERE cmetadata->>'document_id' IS NOT NULL
                        GROUP BY
                            cmetadata->>'document_id',
                            cmetadata->>'source',
                            cmetadata->>'doc_type',
                            cmetadata->>'agent_role'
                        ORDER BY document_id
                        """
                    )
                )
                rows = result.fetchall()
                return [
                    {
                        "document_id": row[0],
                        "source": row[1],
                        "doc_type": row[2],
                        "agent_role": row[3],
                        "chunk_count": row[4],
                    }
                    for row in rows
                ]
        except Exception as exc:
            logger.warning(f"list_documents fallback (table may not exist yet): {exc}")
            return []
        finally:
            engine.dispose()


_vs_instance: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Globalen VectorStore abrufen (Singleton)."""
    global _vs_instance
    if _vs_instance is None:
        _vs_instance = VectorStore()
    return _vs_instance