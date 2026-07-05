"""Embedding-Management – Abstraktion über LangChain-Embedding-Modelle."""

from __future__ import annotations

from typing import Any

from langchain_openai import OpenAIEmbeddings
from loguru import logger

from app.config import settings


class EmbeddingManager:
    """Verwaltet Embedding-Modelle mit einheitlichem Interface."""

    def __init__(self) -> None:
        self._embeddings: Any = None
        self._dimension: int = settings.vector_dimension

    def initialize(self) -> Any:
        """Embedding-Modell initialisieren (lazy Singleton)."""
        if self._embeddings is not None:
            return self._embeddings

        logger.info(
            f"  Initialisiere Embedding-Modell: {settings.openai_embedding_model}"
        )

        self._embeddings = OpenAIEmbeddings(
            model=settings.openai_embedding_model,
            openai_api_key=settings.openai_api_key,
            dimensions=self._dimension,
        )
        return self._embeddings

    @property
    def model(self) -> Any:
        """Zugriff auf das LangChain-Embedding-Modell."""
        if self._embeddings is None:
            self.initialize()
        return self._embeddings

    async def embed_text(self, text: str) -> list[float]:
        """Einzelnen Text embedden."""
        return await self.model.aembed_query(text)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Mehrere Texte embedden."""
        return await self.model.aembed_documents(texts)

    @property
    def dimension(self) -> int:
        return self._dimension


_embedding_manager_instance: EmbeddingManager | None = None


def get_embedding_manager() -> EmbeddingManager:
    global _embedding_manager_instance
    if _embedding_manager_instance is None:
        _embedding_manager_instance = EmbeddingManager()
    return _embedding_manager_instance