"""Shared test fixtures: every test gets a clean, isolated database."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main
from app.db import Base, get_session
from app.main import app as fastapi_app

OWNER = {
    "email": "owner@example.com",
    "password": "correct-horse-battery",
    "confirm_password": "correct-horse-battery",
}


@pytest.fixture()
def make_client(monkeypatch):
    """Factory for test clients that all share one throwaway in-memory database.

    Two clients from the same factory are two browsers talking to one server,
    which is what the account-separation tests need.
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # keep one connection so the in-memory DB survives
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    # Start-up would otherwise create tables in the real database file.
    monkeypatch.setattr(app.main, "init_db", lambda: Base.metadata.create_all(bind=engine))
    fastapi_app.dependency_overrides[get_session] = override_session

    clients: list[TestClient] = []

    def factory() -> TestClient:
        client = TestClient(fastapi_app)
        client.__enter__()
        clients.append(client)
        return client

    # Tests that need a second account insert it straight into the same database.
    factory.new_session = TestSession

    yield factory

    for client in clients:
        client.__exit__(None, None, None)
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def anon_client(make_client):
    """A client with nobody signed in, against an app with no account yet."""
    return make_client()


@pytest.fixture()
def client(make_client):
    """A client signed in as the owner of the data."""
    signed_in = make_client()
    response = signed_in.post("/setup", data=OWNER, follow_redirects=False)
    assert response.status_code == 303, "fixture could not create the first account"
    return signed_in


@pytest.fixture()
def sample_payload():
    return {
        "company": "Acme Corp",
        "role": "Junior Developer",
        "location": "Toronto, ON",
        "url": "https://example.com/job",
        "status": "applied",
        "applied_on": "2026-12-15",
        "notes": "Found on LinkedIn",
    }
