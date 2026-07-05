"""Embedding-Management."""

from __future__ import annotations

from typing import Any

from app.config import settings
from app.llm import build_embeddings


class EmbeddingManager:
    def __init__(self) -> None:
        self._embeddings: Any = None
        self._dimension = settings.vector_dimension

    def initialize(self) -> Any:
        if self._embeddings is not None:
            return self._embeddings
        self._embeddings = build_embeddings()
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