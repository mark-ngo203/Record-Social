"""created_at and updated_at must be the time each row was written, not the time the app started."""
import datetime as dt

from sqlalchemy.orm import Session

from app.repositories.group_repository import GroupRepository
from app.repositories.user_repository import UserRepository
from app.schemas.group_dto import GroupCreateRequest, GroupUpdateRequest
from app.schemas.user_dto import UserUpdateRequest
from tests.factories import make_user


def _now() -> dt.datetime:
    # The columns hold UTC without a time zone.
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def test_new_user_gets_the_current_time(db_session: Session) -> None:
    before = _now()

    user = UserRepository(db_session).create("alice", "fake-hash")

    assert before <= user.created_at <= _now()
    assert before <= user.updated_at <= _now()


def test_updating_a_user_changes_only_updated_at(db_session: Session) -> None:
    repo = UserRepository(db_session)
    user = repo.create("alice", "fake-hash")
    created_at = user.created_at
    before = _now()

    repo.update(user.id, UserUpdateRequest(username="alice2"))

    assert user.created_at == created_at
    assert before <= user.updated_at <= _now()


def test_new_group_gets_the_current_time(db_session: Session) -> None:
    alice = make_user(db_session, username="alice")
    dto = GroupCreateRequest(name="jazz club", max_members=5, album_event_duration="weekly")
    before = _now()

    group = GroupRepository(db_session).create(alice.id, alice.username, dto)

    assert before <= group.created_at <= _now()
    assert before <= group.updated_at <= _now()


def test_updating_a_group_changes_only_updated_at(db_session: Session) -> None:
    alice = make_user(db_session, username="alice")
    repo = GroupRepository(db_session)
    dto = GroupCreateRequest(name="jazz club", max_members=5, album_event_duration="weekly")
    group = repo.create(alice.id, alice.username, dto)
    created_at = group.created_at
    before = _now()

    repo.update(group.id, GroupUpdateRequest(max_members=8))

    assert group.created_at == created_at
    assert before <= group.updated_at <= _now()
