"""Data survives restarts, migrations match the models, and reset really resets."""
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.orm import Session

from app.db import database
from app.db.reset import alembic_config, reset_db
from app.main import app
from app.models import Group, User
from tests.factories import make_group, make_user


def _migrate(engine: Engine, revision: str = "head") -> None:
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), revision)


def test_users_and_groups_survive_app_restarts(empty_db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    _migrate(empty_db_engine)
    # Point the app's own engine at this database, so anything startup does to the schema happens here.
    monkeypatch.setattr(database, "engine", empty_db_engine)
    with Session(empty_db_engine) as db:
        user = make_user(db)
        group = make_group(db, owner=user)
        user_id, group_id = user.id, group.id
        db.commit()

    for _ in range(2):
        with TestClient(app):
            pass

    with Session(empty_db_engine) as db:
        assert db.get(User, user_id) is not None
        assert db.get(Group, group_id) is not None


def test_startup_does_not_create_tables(empty_db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database, "engine", empty_db_engine)

    with TestClient(app):
        pass

    assert inspect(empty_db_engine).get_table_names() == []


def test_migrations_match_models(test_engine: Engine) -> None:
    """Fails when a model changed without a migration (`alembic revision --autogenerate`)."""
    with test_engine.connect() as connection:
        command.check(alembic_config(connection))


def test_downgrade_to_base_then_upgrade_again(empty_db_engine: Engine) -> None:
    _migrate(empty_db_engine)

    with empty_db_engine.begin() as connection:
        command.downgrade(alembic_config(connection), "base")
    assert inspect(empty_db_engine).get_table_names() == ["alembic_version"]

    _migrate(empty_db_engine)
    assert "users" in inspect(empty_db_engine).get_table_names()


def test_storing_rounds_keeps_users_groups_and_memberships(empty_db_engine: Engine) -> None:
    _migrate(empty_db_engine, "0002")
    # Plain SQL, because the models already describe the newer tables.
    with empty_db_engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO users (id, username, role, created_at, updated_at) VALUES (1, 'alice', 'user', now(), now())"
        ))
        connection.execute(text(
            "INSERT INTO groups (id, name, owner_id, max_members, album_event_duration, created_at, updated_at) "
            "VALUES (1, 'jazz club', 1, 5, 'weekly', now(), now())"
        ))
        connection.execute(text("INSERT INTO group_user (user_id, group_id, name, role) VALUES (1, 1, 'alice', 'owner')"))

    _migrate(empty_db_engine)

    with Session(empty_db_engine) as db:
        group = db.scalars(select(Group)).one()
        assert (group.name, group.nominating_days) == ("jazz club", 3)
        assert [(m.user_id, m.role) for m in group.members] == [(1, "owner")]
        assert group.rounds == []


def test_reset_empties_and_rebuilds_the_database(empty_db_engine: Engine) -> None:
    _migrate(empty_db_engine)
    with Session(empty_db_engine) as db:
        make_user(db)
        db.execute(text("CREATE TABLE left_over_from_another_branch (id int)"))
        db.commit()

    reset_db(empty_db_engine)

    tables = inspect(empty_db_engine).get_table_names()
    assert "users" in tables
    assert "left_over_from_another_branch" not in tables
    with Session(empty_db_engine) as db:
        assert db.scalars(select(User)).all() == []


def test_reset_works_on_a_database_created_before_migrations(empty_db_engine: Engine) -> None:
    """Existing dev databases have the tables but no alembic_version."""
    database.Base.metadata.create_all(empty_db_engine)

    reset_db(empty_db_engine)

    assert "alembic_version" in inspect(empty_db_engine).get_table_names()
