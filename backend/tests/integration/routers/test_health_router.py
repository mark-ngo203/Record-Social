"""Integration tests for GET /health. All are anonymous, because deploys call it without a token."""
import socket
import threading
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.db.database import engine, get_db
from app.main import app

# Longer than the app's connect_timeout, so the silence only ends first if that limit is missing.
SILENCE_SECONDS = 9


@pytest.fixture
def silent_database() -> Iterator[None]:
    """Point the app's own engine at a server that accepts connections but never replies.

    Using the app's engine is the point: the test then depends on its real connection settings.
    """
    server = socket.create_server(("127.0.0.1", 0))
    # Hanging up ends the wait, so a missing limit fails the test instead of blocking it forever.
    hang_up = threading.Timer(SILENCE_SECONDS, server.close)

    def _redirect(dialect, conn_rec, cargs, cparams) -> None:
        cparams.update(host="127.0.0.1", port=server.getsockname()[1])

    event.listen(engine, "do_connect", _redirect)
    hang_up.start()

    yield

    hang_up.cancel()
    server.close()
    event.remove(engine, "do_connect", _redirect)


def test_returns_200_when_database_is_reachable(test_client: TestClient) -> None:
    resp = test_client.get("/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_returns_503_without_details_when_database_is_unreachable(
    test_client: TestClient, unreachable_db_session: Session
) -> None:
    app.dependency_overrides[get_db] = lambda: unreachable_db_session

    resp = test_client.get("/health")

    assert resp.status_code == 503
    # Exact match: the route is public, so the database host and user must not leak into the body.
    assert resp.json() == {"detail": "Database unavailable"}


def test_returns_503_within_the_time_limit_when_database_never_replies(silent_database: None) -> None:
    # No test_client fixture here: it would replace the app's engine with the test database.
    with TestClient(app) as client:
        start = time.monotonic()
        resp = client.get("/health")
        elapsed = time.monotonic() - start

    assert resp.status_code == 503
    assert elapsed < SILENCE_SECONDS - 1, "nothing limited how long the app waited for a connection"
