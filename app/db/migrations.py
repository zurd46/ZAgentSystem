"""Datenbank-Setup: aktiviert die pgvector-Extension.

Die eigentlichen Vektor-Tabellen (``langchain_pg_collection`` /
``langchain_pg_embedding``) werden von ``langchain-postgres`` (PGVector)
bei Bedarf automatisch angelegt. Dieses Modul stellt lediglich sicher, dass
die ``vector``-Extension in PostgreSQL vorhanden ist.
"""

from __future__ import annotations

from loguru import logger
from sqlalchemy import text

from app.db.connection import db_manager


async def run_migrations() -> None:
    """pgvector-Extension aktivieren (idempotent).

    Nutzt eine synchrone SQLAlchemy-Session innerhalb des async-Kontextmanagers;
    ``session.execute`` darf hier NICHT ``await``-et werden (psycopg2 ist synchron).
    """
    logger.info("Running database migrations...")
    async with db_manager.get_session() as session:
        session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        logger.info("pgvector extension enabled")
    logger.info("Migrations completed successfully")
