"""Database connection management with SQLAlchemy session factory."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import contextmanager
from typing import Any

from loguru import logger
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


class DatabaseManager:
    """Manages the database engine, session factory, and lifecycle."""

    def __init__(self, database_url: str | None = None) -> None:
        self._database_url = database_url or settings.database_url
        self._engine: Any = None
        self._session_factory: Any = None

    def initialize(self) -> None:
        """Create engine and session factory."""
        logger.info(f"Initializing database connection to {self._database_url}")
        self._engine = create_engine(
            self._database_url,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,
            echo=False,
        )
        self._session_factory = sessionmaker(bind=self._engine, autoflush=False)
        logger.info("Database engine initialized")

    @property
    def engine(self) -> Any:
        if self._engine is None:
            self.initialize()
        return self._engine

    @property
    def session_factory(self) -> Any:
        if self._session_factory is None:
            self.initialize()
        return self._session_factory

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """Provide a transactional scope around a series of operations."""
        session: Session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    async def check_health(self) -> bool:
        """Check if the database is reachable."""
        try:
            def _check_health() -> None:
                with self.get_session() as session:
                    session.execute(text("SELECT 1"))

            await asyncio.to_thread(_check_health)
            return True
        except Exception as exc:
            logger.error(f"Database health check failed: {exc}")
            return False

    async def enable_pgvector(self) -> None:
        """Enable the pgvector extension if not already enabled."""
        def _enable_pgvector() -> None:
            with self.get_session() as session:
                session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

        await asyncio.to_thread(_enable_pgvector)
        logger.info("pgvector extension enabled")


# Global singleton
db_manager = DatabaseManager()


async def init_db() -> None:
    """Initialize the database (create tables, enable extensions)."""
    db_manager.initialize()
    await db_manager.enable_pgvector()
    await asyncio.to_thread(Base.metadata.create_all, db_manager.engine)
    logger.info("Database initialized successfully")


async def get_db_session() -> AsyncGenerator[Session, None]:
    """FastAPI dependency for getting a database session."""
    with db_manager.get_session() as session:
        yield session