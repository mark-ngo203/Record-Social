"""Integration tests for GET /health. Both are anonymous, because deploys call it without a token."""
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.main import app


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
