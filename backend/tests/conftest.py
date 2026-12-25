"""
Core test fixtures.

Requires Docker to be running — the session-scoped `postgres_container`
fixture spins up a throwaway PostgreSQL 18 container via testcontainers.
Each test function receives a `db_session` bound to a transaction that is
rolled back after the test, keeping the database clean between tests.
"""
import os

# Set placeholder env vars before any app module is imported so that
# app.core.config builds a valid-looking (but unused) DB_URL string.
os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("POSTGRES_DB", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-not-for-production-use")

from collections.abc import Iterator

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session
from testcontainers.postgres import PostgresContainer

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.reset import alembic_config
from app.main import app
from app.models.user import User

# ---------------------------------------------------------------------------
# Session-scoped: one PostgreSQL container + schema for the entire test run.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("postgres:18") as container:
        yield container


@pytest.fixture(scope="session")
def test_engine(postgres_container):
    url = postgres_container.get_connection_url()
    engine = create_engine(url, echo=False, pool_pre_ping=True)
    # Build the schema the way real databases get it, so the whole suite runs against the migrations.
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    yield engine
    engine.dispose()


# ---------------------------------------------------------------------------
# An empty database of its own, for tests that change the schema or commit for
# real and so can't share the rolled-back transaction below.
# ---------------------------------------------------------------------------

@pytest.fixture
def empty_db_engine(test_engine) -> Iterator[Engine]:
    admin = test_engine.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("CREATE DATABASE scratch"))
    engine = create_engine(make_url(test_engine.url).set(database="scratch"))

    yield engine

    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE scratch WITH (FORCE)"))


# ---------------------------------------------------------------------------
# Function-scoped: each test gets a fresh transactional savepoint that is
# rolled back on teardown so tests never share state.
# ---------------------------------------------------------------------------

@pytest.fixture
def db_session(test_engine):
    """
    Wraps each test in an outer transaction + savepoint so that any
    session.commit() calls inside the code under test are effectively
    no-ops from the test's perspective — everything is rolled back at
    teardown.
    """
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    yield session

    session.close()
    transaction.rollback()
    connection.close()


# ---------------------------------------------------------------------------
# A session whose database refuses connections, for testing an outage.
# ---------------------------------------------------------------------------

@pytest.fixture
def unreachable_db_session() -> Iterator[Session]:
    # Port 1 is reserved and nothing listens on it, so connecting fails immediately.
    engine = create_engine("postgresql://test:test@127.0.0.1:1/test")
    with Session(engine) as session:
        yield session
    engine.dispose()


# ---------------------------------------------------------------------------
# FastAPI TestClient with the production DB dependency swapped out for the
# test session.
# ---------------------------------------------------------------------------

@pytest.fixture
def test_client(db_session):
    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Auth override: skip token verification and act as a given user.
#
# Use for business-rule tests where *who* is asking matters but *how they
# authenticated* doesn't. Do NOT use for tests of the auth chain itself
# (expired/forged tokens, missing headers): the override bypasses all of it.
# ---------------------------------------------------------------------------

@pytest.fixture
def login_as(test_client):
    """Call `login_as(user)` to make every request in this test run as `user`."""
    def _login_as(user: User) -> None:
        app.dependency_overrides[get_current_user] = lambda: user

    yield _login_as

    # Never let an override leak into the next test (test_client also clears all overrides).
    app.dependency_overrides.pop(get_current_user, None)
