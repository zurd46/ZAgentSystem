"""Database migration helper to create and evolve the schema."""

from __future__ import annotations

import asyncio

from loguru import logger
from sqlalchemy import text

from app.db.connection import Base, db_manager


async def run_migrations() -> None:
    """
    Run database migrations:
    1. Enable pgvector extension
    2. Create all ORM tables
    3. Create additional indexes for performance
    """
    logger.info("Running database migrations...")

    def _run_migrations_sync() -> None:
        with db_manager.get_session() as session:
            session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            logger.info("pgvector extension enabled")

            Base.metadata.create_all(db_manager.engine)
            logger.info("Vector store tables created")

            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_chunks_agent_role ON rag_chunks(agent_role)",
                "CREATE INDEX IF NOT EXISTS idx_chunks_doc_type ON rag_chunks(doc_type)",
                "CREATE INDEX IF NOT EXISTS idx_documents_source ON rag_documents(source)",
            ]
            for idx in indexes:
                try:
                    session.execute(text(idx))
                except Exception as exc:
                    logger.warning(f"Index creation warning: {exc}")

    await asyncio.to_thread(_run_migrations_sync)

    logger.info("Migrations completed successfully")