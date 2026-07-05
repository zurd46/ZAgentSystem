from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database.base import Base

# SQLite database file path
SQLITE_URL = "sqlite:///./url_shortener.db"

# Create SQLite engine with check_same_thread=False for thread safety in FastAPI
engine = create_engine(
    SQLITE_URL, connect_args={"check_same_thread": False}
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Dependency to get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_db_and_tables():
    """Create all tables in the database."""
    Base.metadata.create_all(bind=engine)