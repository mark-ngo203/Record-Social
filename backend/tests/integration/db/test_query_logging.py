"""The app's own engine must never write query values, such as password hashes, to the logs."""
import logging
from collections.abc import Iterator

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from app.db.database import engine as app_engine
from app.db.reset import alembic_config
from app.main import app, formatter


@pytest.fixture
def app_engine_on_test_db(empty_db_engine: Engine) -> Iterator[Engine]:
    """Connect the app's own engine to a migrated test database.

    Other tests replace the app's engine, so they can't show what its real settings log.
    """
    with empty_db_engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    url = empty_db_engine.url

    def _redirect(dialect, conn_rec, cargs, cparams) -> None:
        cparams.update(host=url.host, port=url.port, user=url.username, password=url.password, dbname=url.database)

    event.listen(app_engine, "do_connect", _redirect)
    yield app_engine
    event.remove(app_engine, "do_connect", _redirect)
    app_engine.dispose()


@pytest.mark.parametrize("echo", [False, True], ids=["query log off", "query log on"])
def test_password_hash_is_never_logged(
    app_engine_on_test_db: Engine,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    echo: bool,
) -> None:
    monkeypatch.setattr(app_engine_on_test_db, "echo", echo)
    caplog.set_level(logging.INFO)
    payload = {"username": "mia", "password": "correct-horse-battery"}

    with TestClient(app) as client:
        assert client.post("/api/v1/users/", json=payload).status_code == 201
        # A taken username logs the database error, which would contain the values of the failed INSERT.
        assert client.post("/api/v1/users/", json=payload).status_code == 409

    # Format the records the way the app prints them, so values passed through `extra` are included.
    output = "\n".join(formatter.format(record) for record in caplog.records)
    assert "Username already exists" in output
    assert any(record.name.startswith("sqlalchemy.engine") for record in caplog.records) is echo
    assert "$argon2" not in output
