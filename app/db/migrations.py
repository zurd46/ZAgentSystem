"""Database migration helper to create and evolve the schema."""

from __future__ import annotations

from loguru import logger
from sqlalchemy import text

from app.db.connection import db_manager


async def run_migrations() -> None:
    """
    Run database migrations:
    1. Enable pgvector extension
    2. Create all ORM tables
    3. Create additional indexes for performance
    """
    logger.info("Running database migrations...")

    async with db_manager.get_session() as session:
        # pgvector extension
        await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        logger.info("pgvector extension enabled")

        # Create tables from ORM models
        from app.db.vector_store import VectorBase
        VectorBase.metadata.create_all(db_manager.engine)
        logger.info("Vector store tables created")

        # Additional indexes
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_chunks_agent_role ON rag_chunks(agent_role)",
            "CREATE INDEX IF NOT EXISTS idx_chunks_doc_type ON rag_chunks(doc_type)",
            "CREATE INDEX IF NOT EXISTS idx_documents_source ON rag_documents(source)",
        ]
        for idx in indexes:
            try:
                await session.execute(text(idx))
            except Exception as exc:
                logger.warning(f"Index creation warning: {exc}")

        await session.commit()

    logger.info("Migrations completed successfully")