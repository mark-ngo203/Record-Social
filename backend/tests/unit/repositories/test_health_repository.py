"""Unit tests for HealthRepository, against a real PostgreSQL database."""
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.repositories.health_repository import HealthRepository


def test_ping_succeeds_when_database_answers(db_session: Session) -> None:
    HealthRepository(db_session).ping()


def test_ping_raises_when_database_is_unreachable(unreachable_db_session: Session) -> None:
    with pytest.raises(OperationalError):
        HealthRepository(unreachable_db_session).ping()
