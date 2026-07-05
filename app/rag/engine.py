"""Central RAG Engine – combines embedding, vector store, and retriever."""

from __future__ import annotations

from typing import Any

from langchain.text_splitter import RecursiveCharacterTextSplitter
from loguru import logger

from app.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.db.vector_store import DocumentRecord, VectorBase, get_vector_store
from app.models.enums import AgentRole
from app.models.schemas import RAGQuery, RAGResult
from app.rag.embedding import get_embedding_manager
from app.rag.retriever import Retriever


class RAGEngine:
    """
    Central RAG Engine that provides:
    - Document ingestion (chunking, embedding, storing)
    - Semantic + metadata-filtered retrieval
    - Agent-aware context injection
    - Cross-agent knowledge sharing
    """

    def __init__(self) -> None:
        self._embeddings = get_embedding_manager()
        self._vector_store = get_vector_store()
        self._retriever = Retriever()
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize all RAG components."""
        if self._initialized:
            return

        self._embeddings.initialize()
        self._vector_store.initialize(embeddings=self._embeddings.model)
        self._initialized = True
        logger.info("RAG Engine initialized successfully")

    async def ingest_document(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
        document_id: str | None = None,
    ) -> list[str]:
        """
        Ingest a document into the RAG system.

        Steps:
        1. Split into chunks
        2. Generate embeddings
        3. Store in vector DB with metadata
        """
        if not self._initialized:
            await self.initialize()

        metadata = metadata or {}

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
        )

        chunks = text_splitter.split_text(content)
        logger.info(f"Splitting document into {len(chunks)} chunks")

        metadatas = []
        chunk_ids = []

        for i, chunk in enumerate(chunks):
            chunk_meta = {
                **metadata,
                "chunk_index": i,
                "chunk_id": f"{document_id or 'doc'}_chunk_{i}",
                "document_id": document_id or f"doc_{hash(content[:100])}",
            }
            metadatas.append(chunk_meta)
            chunk_ids.append(chunk_meta["chunk_id"])

        ids = await self._vector_store.add_documents(
            texts=chunks,
            metadatas=metadatas,
            ids=chunk_ids,
        )

        logger.info(f"Ingested document with {len(ids)} chunks")
        return ids

    async def query(
        self,
        query: str,
        agent_role: AgentRole | None = None,
        filter_criteria: dict[str, Any] | None = None,
        top_k: int = 5,
    ) -> RAGResult:
        """Query the RAG system with semantic search and optional metadata filters."""
        if not self._initialized:
            await self.initialize()

        rag_query = RAGQuery(
            query=query,
            agent_role=agent_role,
            filter_criteria=filter_criteria or {},
            top_k=top_k,
        )
        return await self._retriever.retrieve(rag_query)

    async def query_for_agent(
        self,
        query: str,
        agent_role: AgentRole,
        top_k: int = 5,
    ) -> str:
        """
        Query RAG and return a formatted context string for an agent prompt.
        This is the primary method used by agents to gather context.
        """
        result = await self.query(query=query, agent_role=agent_role, top_k=top_k)

        if not result.chunks:
            return "No relevant context found in the knowledge base."

        context_parts = []
        for i, chunk in enumerate(result.chunks):
            source = chunk.metadata.get("source", "unknown")
            score = chunk.get("score", 0.0)
            context_parts.append(
                f"[Context {i + 1}] (source: {source}, relevance: {score:.2f})\n"
                f"{chunk.content}\n"
            )

        return "\n---\n".join(context_parts)

    async def share_knowledge(
        self,
        from_role: AgentRole,
        to_role: AgentRole,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> list[str]:
        """
        Cross-agent knowledge sharing: one agent shares information with another
        via the RAG system. The content is ingested with both roles in metadata
        so the receiving agent can find it via schema-filtered search.
        """
        meta = {
            **(metadata or {}),
            "from_role": from_role.value,
            "to_role": to_role.value,
            "source": f"agent:{from_role.value}",
            "agent_role": to_role.value,  # Makes it findable by the recipient
            "doc_type": "agent_communication",
        }
        return await self.ingest_document(content=content, metadata=meta)


# Global singleton
rag_engine = RAGEngine()


def get_rag_engine() -> RAGEngine:
    """Get the global RAG engine instance."""
    return rag_engine