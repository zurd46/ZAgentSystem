"""Database connection management with SQLAlchemy async session factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from loguru import logger
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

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

    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[Any, None]:
        """Provide a transactional scope around a series of operations."""
        session = self.session_factory()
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
            async with self.get_session() as session:
                await session.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            logger.error(f"Database health check failed: {exc}")
            return False

    async def enable_pgvector(self) -> None:
        """Enable the pgvector extension if not already enabled."""
        async with self.get_session() as session:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await session.commit()
        logger.info("pgvector extension enabled")


# Global singleton
db_manager = DatabaseManager()


async def init_db() -> None:
    """Initialize the database (create tables, enable extensions)."""
    db_manager.initialize()
    await db_manager.enable_pgvector()
    Base.metadata.create_all(db_manager.engine)
    logger.info("Database initialized successfully")


async def get_db_session() -> AsyncGenerator[Any, None]:
    """FastAPI dependency for getting a database session."""
    async with db_manager.get_session() as session:
        yield session