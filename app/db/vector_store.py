"""Vector store implementation using PostgreSQL + pgvector for hybrid search."""

from __future__ import annotations

from typing import Any

import numpy as np
from langchain_postgres.vectorstores import PGVector
from loguru import logger
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

from app.config import settings

VectorBase = declarative_base()


class DocumentRecord(VectorBase):
    """ORM model for tracked documents in the vector store."""

    __tablename__ = "rag_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(String(255), unique=True, nullable=False, index=True)
    title = Column(String(500), nullable=True)
    source = Column(String(255), nullable=True)
    agent_role = Column(String(50), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    chunks = relationship("ChunkRecord", back_populates="document", cascade="all, delete-orphan")


class ChunkRecord(VectorBase):
    """ORM model for individual chunks with their metadata."""

    __tablename__ = "rag_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chunk_id = Column(String(255), unique=True, nullable=False, index=True)
    document_id = Column(String(255), ForeignKey("rag_documents.document_id"), nullable=False)
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, default=0)
    agent_role = Column(String(50), nullable=True, index=True)
    doc_type = Column(String(100), nullable=True)  # e.g. "requirement", "architecture", "code"
    tags = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("DocumentRecord", back_populates="chunks")


class VectorStore:
    """High-level vector store wrapper with hybrid search (vector + metadata)."""

    def __init__(self, connection_string: str | None = None) -> None:
        self._connection_string = connection_string or settings.database_url.replace(
            "+psycopg2", ""
        )
        self._collection_name = "zagent_embeddings"
        self._embedding_function: Any = None
        self._vector_store: PGVector | None = None

    def initialize(self, embeddings: Any) -> None:
        """Initialize the PGVector store with an embedding function."""
        self._embedding_function = embeddings
        self._vector_store = PGVector(
            embeddings=self._embedding_function,
            collection_name=self._collection_name,
            connection=self._connection_string,
            use_jsonb=True,
        )
        logger.info(f"Vector store initialized (collection='{self._collection_name}')")

    async def add_documents(
        self,
        texts: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
    ) -> list[str]:
        """Add documents to the vector store."""
        if self._vector_store is None:
            raise RuntimeError("Vector store not initialized. Call initialize() first.")

        ids = await self._vector_store.aadd_texts(
            texts=texts,
            metadatas=metadatas or [{}] * len(texts),
            ids=ids,
        )
        logger.info(f"Added {len(ids)} documents to vector store")
        return ids

    async def similarity_search(
        self,
        query: str,
        k: int = 5,
        filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, dict[str, Any], float]]:
        """
        Perform hybrid search: semantic vector similarity + metadata filtering.

        Returns list of (content, metadata, score) tuples.
        """
        if self._vector_store is None:
            raise RuntimeError("Vector store not initialized. Call initialize() first.")

        results = await self._vector_store.asimilarity_search_with_relevance_scores(
            query=query,
            k=k,
            filter=filter,
        )

        parsed = []
        for doc, score in results:
            parsed.append((doc.page_content, doc.metadata, float(score)))

        logger.debug(
            f"Vector search: query='{query[:50]}...' filter={filter} -> {len(parsed)} results"
        )
        return parsed

    async def hybrid_search(
        self,
        query: str,
        agent_role: str | None = None,
        doc_type: str | None = None,
        tags: list[str] | None = None,
        k: int = 5,
    ) -> list[tuple[str, dict[str, Any], float]]:
        """
        Hybrid search with combined metadata filters.
        This is the primary search method used by the RAG engine.
        """
        filters: dict[str, Any] = {}
        if agent_role:
            filters["agent_role"] = agent_role
        if doc_type:
            filters["doc_type"] = doc_type
        if tags:
            filters["tags"] = ",".join(tags)

        return await self.similarity_search(query=query, k=k, filter=filters or None)

    async def delete_document(self, document_id: str) -> None:
        """Delete a document and its chunks."""
        if self._vector_store is None:
            raise RuntimeError("Vector store not initialized.")
        await self._vector_store.adelete(ids=[document_id])
        logger.info(f"Deleted document {document_id} from vector store")


# Global singleton
vector_store = VectorStore()


def get_vector_store() -> VectorStore:
    """Get the global vector store instance."""
    return vector_store