"""Embedding-Management."""

from __future__ import annotations

from typing import Any

from langchain_openai import OpenAIEmbeddings
from loguru import logger

from app.config import settings


class EmbeddingManager:
    def __init__(self) -> None:
        self._embeddings: Any = None
        self._dimension = settings.vector_dimension

    def initialize(self) -> Any:
        if self._embeddings is not None:
            return self._embeddings
        self._embeddings = OpenAIEmbeddings(model=settings.openai_embedding_model, openai_api_key=settings.openai_api_key, dimensions=self._dimension)
        logger.info(f"  Embedding Model: {settings.openai_embedding_model}")
        return self._embeddings

    @property
    def model(self) -> Any:
        if self._embeddings is None:
            self.initialize()
        return self._embeddings

    async def embed_text(self, text: str) -> list[float]:
        return await self.model.aembed_query(text)


_emb_instance: EmbeddingManager | None = None

def get_embedding_manager() -> EmbeddingManager:
    global _emb_instance
    if _emb_instance is None:
        _emb_instance = EmbeddingManager()
    return _emb_instance