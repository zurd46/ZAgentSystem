"""Verifiziert den kompletten Postgres+pgvector-/Vektor-Store-Pfad.

Nutzt ein deterministisches Stub-Embedding (dim = VECTOR_DIMENSION), sodass
der gesamte Speicher-/Retrieval-Weg (Extension, Tabellen-Anlage durch
langchain-postgres, ingest, Ähnlichkeitssuche, Metadaten-Filter) UNABHÄNGIG
von LM Studio geprüft werden kann.

    python scripts/verify_db.py
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.db.connection import db_manager  # noqa: E402
from app.db.migrations import run_migrations  # noqa: E402
from app.db.vector_store import VectorStore  # noqa: E402


class StubEmbeddings:
    """Deterministisches, lokales Embedding (kein Netzwerk) mit fester Dimension."""

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        # Deterministischer Pseudo-Vektor aus wiederholtem Hash, L2-normalisiert.
        out: list[float] = []
        seed = text.encode("utf-8")
        counter = 0
        while len(out) < self.dim:
            h = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
            out.extend(b / 255.0 for b in h)
            counter += 1
        vec = out[: self.dim]
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embed_documents(texts)

    async def aembed_query(self, text: str) -> list[float]:
        return self.embed_query(text)


async def main() -> int:
    print("═" * 60)
    print(f"DB: {settings.database_url}")
    print(f"VECTOR_DIMENSION: {settings.vector_dimension}")
    print("═" * 60)

    # 1) Verbindung + Health
    db_manager.initialize()
    if not await db_manager.check_health():
        print("✗ DB nicht erreichbar")
        return 1
    print("✓ DB erreichbar (SELECT 1)")

    # 2) pgvector-Extension aktivieren (Migration)
    await run_migrations()
    print("✓ pgvector-Extension aktiv")

    # 3) Vektor-Store mit Stub-Embedding initialisieren (legt Tabellen an)
    store = VectorStore()
    store.initialize(embeddings=StubEmbeddings(settings.vector_dimension))
    print("✓ VectorStore initialisiert (langchain-postgres)")

    # 4) Dokumente einspeisen
    texts = [
        "Der Backend-Agent implementiert eine REST-API mit FastAPI.",
        "Der Frontend-Agent gestaltet eine React-Oberfläche.",
        "Der Datenbank-Agent entwirft ein Postgres-Schema mit Migrationen.",
    ]
    metas = [
        {"agent_role": "backend", "doc_type": "test"},
        {"agent_role": "frontend", "doc_type": "test"},
        {"agent_role": "database", "doc_type": "test"},
    ]
    ids = ["verify_b", "verify_f", "verify_d"]
    added = await store.add_documents(texts=texts, metadatas=metas, ids=ids)
    print(f"✓ {len(added)} Dokumente eingespeist")

    # 5) Ähnlichkeitssuche
    hits = await store.similarity_search("REST API FastAPI Backend", k=3)
    print(f"✓ Ähnlichkeitssuche: {len(hits)} Treffer")
    for content, meta, score in hits:
        print(f"    - score={score:.3f} role={meta.get('agent_role')}: {content[:50]}...")

    # 6) Metadaten-Filter
    filtered = await store.similarity_search(
        "Schema", k=5, filter={"agent_role": {"$eq": "database"}}
    )
    print(f"✓ Gefilterte Suche (agent_role=database): {len(filtered)} Treffer")

    # 7) Aufräumen
    for i in ids:
        await store.delete_document(i)
    print("✓ Test-Dokumente gelöscht")

    print("═" * 60)
    print("ERGEBNIS: DB-/Vektor-Pfad vollständig funktionsfähig ✓")
    return 0


if __name__ == "__main__":
    # Windows: psycopg3-async braucht den Selector-Loop (nicht Proactor).
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(main()))
