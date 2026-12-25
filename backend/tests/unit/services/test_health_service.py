"""Unit tests for HealthService. The repository is a MagicMock, so no database is involved."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.exceptions.health_exceptions import DatabaseUnavailableError
from app.services.health_service import HealthService


def test_check_returns_ok_when_database_answers() -> None:
    repo = MagicMock()

    assert HealthService(repo).check().status == "ok"
    repo.ping.assert_called_once_with()


@pytest.mark.parametrize(
    "error",
    [
        OperationalError("SELECT 1", {}, Exception("connection refused")),
        PoolTimeoutError("QueuePool limit reached"),
    ],
    ids=["unreachable", "pool exhausted"],
)
def test_check_raises_domain_error_when_database_fails(error: SQLAlchemyError) -> None:
    repo = MagicMock()
    repo.ping.side_effect = error

    with pytest.raises(DatabaseUnavailableError):
        HealthService(repo).check()
