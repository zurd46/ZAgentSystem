"""Embedding management – abstraction over LangChain embedding models."""

from __future__ import annotations

from typing import Any

from langchain_openai import OpenAIEmbeddings
from loguru import logger

from app.config import settings


class EmbeddingManager:
    """Manages embedding models and provides a unified interface."""

    def __init__(self) -> None:
        self._embeddings: Any = None
        self._dimension: int = settings.vector_dimension

    def initialize(self) -> Any:
        """Initialize the embedding model (lazy singleton)."""
        if self._embeddings is not None:
            return self._embeddings

        logger.info(
            f"Initializing embedding model: {settings.openai_embedding_model} "
            f"(dimension={self._dimension})"
        )

        self._embeddings = OpenAIEmbeddings(
            model=settings.openai_embedding_model,
            openai_api_key=settings.openai_api_key,
            dimensions=self._dimension,
        )
        return self._embeddings

    @property
    def model(self) -> Any:
        """Get the underlying LangChain embeddings model."""
        if self._embeddings is None:
            self.initialize()
        return self._embeddings

    async def embed_text(self, text: str) -> list[float]:
        """Embed a single text string."""
        return await self.model.aembed_query(text)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple text strings."""
        return await self.model.aembed_documents(texts)

    @property
    def dimension(self) -> int:
        return self._dimension


# Global singleton
embedding_manager = EmbeddingManager()


def get_embedding_manager() -> EmbeddingManager:
    """Get the global embedding manager instance."""
    return embedding_manager