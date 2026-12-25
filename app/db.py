"""Database engine and session handling."""
import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def normalise_database_url(url: str) -> str:
    """Point a Postgres URL at psycopg 3, whatever shape the host hands over.

    Managed Postgres providers give out `postgres://` or `postgresql://` URLs.
    SQLAlchemy reads both as a request for psycopg 2, which is not installed,
    so the app would fail on start-up with a driver error that says nothing
    about the real problem.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return f"postgresql+psycopg://{url[len(prefix):]}"
    return url


# SQLite locally; set DATABASE_URL to a Postgres URL in production.
DATABASE_URL = normalise_database_url(os.getenv("DATABASE_URL", "sqlite:///./jobtrail.db"))

IS_SQLITE = DATABASE_URL.startswith("sqlite")

# check_same_thread is a SQLite-only setting that lets the web server reuse
# the connection across request threads.
connect_args = {"check_same_thread": False} if IS_SQLITE else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    # Serverless Postgres suspends an idle database, which leaves dead
    # connections in the pool. Test one before handing it to a request.
    pool_pre_ping=not IS_SQLITE,
)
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
