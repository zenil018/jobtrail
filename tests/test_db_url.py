"""The DATABASE_URL a host hands over is not always one SQLAlchemy can use."""
from app.db import normalise_database_url


def test_bare_postgres_urls_are_pointed_at_psycopg3():
    # Neon, Render and Heroku all hand out one of these two shapes.
    assert normalise_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalise_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"


def test_query_parameters_survive():
    url = normalise_database_url("postgresql://u:p@host/db?sslmode=require&channel_binding=require")
    assert url == "postgresql+psycopg://u:p@host/db?sslmode=require&channel_binding=require"


def test_an_explicit_driver_is_left_alone():
    for url in (
        "postgresql+psycopg://u:p@host/db",
        "postgresql+asyncpg://u:p@host/db",
        "sqlite:///./jobtrail.db",
        "sqlite://",
    ):
        assert normalise_database_url(url) == url
