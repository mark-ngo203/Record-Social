"""The guards in front of the reset command. `reset_db` itself is tested in tests/integration/db."""
from unittest.mock import MagicMock

import pytest

from app.core.config import config
from app.db import reset


@pytest.fixture
def reset_db(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr(reset, "reset_db", mock)
    return mock


@pytest.mark.parametrize("app_env", ["production", "staging", ""])
def test_refuses_outside_development_even_with_yes(
    monkeypatch: pytest.MonkeyPatch, reset_db: MagicMock, app_env: str
) -> None:
    monkeypatch.setattr(config, "APP_ENV", app_env)

    assert reset.main(["--yes"]) == 1
    reset_db.assert_not_called()


@pytest.mark.parametrize(("answer", "should_reset"), [("y", True), ("n", False), ("", False)])
def test_asks_before_resetting(
    monkeypatch: pytest.MonkeyPatch, reset_db: MagicMock, answer: str, should_reset: bool
) -> None:
    monkeypatch.setattr(config, "APP_ENV", "development")
    monkeypatch.setattr("builtins.input", lambda _prompt: answer)

    reset.main([])

    assert reset_db.called is should_reset


def test_yes_skips_the_question(monkeypatch: pytest.MonkeyPatch, reset_db: MagicMock) -> None:
    monkeypatch.setattr(config, "APP_ENV", "development")

    assert reset.main(["--yes"]) == 0
    reset_db.assert_called_once()
