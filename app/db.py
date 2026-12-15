"""Database engine and session handling."""
import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# SQLite locally; set DATABASE_URL to a Postgres URL in production.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./jobtrail.db")

# check_same_thread is a SQLite-only setting that lets the web server reuse
# the connection across request threads.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def get_session() -> Iterator[Session]:
    """Yield a session per request and always close it."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db() -> None:
    """Create tables that do not exist yet."""
    from app import models  # noqa: F401  (import registers the models)

    Base.metadata.create_all(bind=engine)
