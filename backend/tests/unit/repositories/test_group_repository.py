"""
Unit tests for GroupRepository.

These tests hit a real PostgreSQL database (provided by the session-scoped
testcontainers fixture) but every test is wrapped in a transaction that is
rolled back on teardown, so tests are fully isolated from each other.
"""
import datetime as dt

import pytest
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.models.album import Album
from app.models.album_vote import AlbumVote
from app.models.candidate_pool import CandidatePool
from app.models.group import Group
from app.models.group_album_history import GroupAlbumHistory
from app.models.group_user import GroupUser
from app.models.group_user_album_history import GroupUserAlbumHistory
from app.models.user import User
from app.repositories.group_repository import GroupRepository
from app.schemas.group_dto import GroupCreateRequest
from tests.factories import make_group, make_group_user, make_user


def _populated_group(db_session) -> tuple[Group, User, Album]:
    """Create a group that has a row in every table that depends on it."""
    user = User(username="owner", password_hash=None, email=None)
    album = Album(
        title="Album",
        artist="Artist",
        release_date=dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc),
        cover_art="cover.png",
    )
    db_session.add_all([user, album])
    db_session.flush()

    group = GroupRepository(db_session).create(
        user.id,
        user.username,
        GroupCreateRequest(name="bookclub", max_members=5, album_event_duration="weekly"),
    )

    db_session.add_all([
        CandidatePool(album_id=album.id, group_id=group.id),
        GroupAlbumHistory(group_id=group.id, album_id=album.id, month=1, year=2024),
    ])
    db_session.flush()

    db_session.add_all([
        AlbumVote(
            user_id=user.id,
            group_id=group.id,
            album_id=album.id,
            candidate_group_id=group.id,
        ),
        GroupUserAlbumHistory(
            user_id=user.id,
            group_id=group.id,
            history_group_id=group.id,
            album_id=album.id,
        ),
    ])
    db_session.commit()

    return group, user, album


class TestGroupRepositoryCreate:

    def test_adds_owner_as_member(self, db_session):
        alice = make_user(db_session, username="alice")
        dto = GroupCreateRequest(name="jazz club", max_members=5, album_event_duration="weekly")

        group = GroupRepository(db_session).create(alice.id, alice.username, dto)

        members = db_session.query(GroupUser).filter(GroupUser.group_id == group.id).all()
        assert [(m.user_id, m.name, m.role) for m in members] == [(alice.id, "alice", "owner")]

    def test_failed_owner_membership_leaves_no_group(self, db_session):
        # Both rows share one commit: a membership insert that fails must not leave an ownerless group behind.
        alice = make_user(db_session, username="alice")
        db_session.commit()
        dto = GroupCreateRequest(name="jazz club", max_members=5, album_event_duration="weekly")

        with pytest.raises(IntegrityError):
            GroupRepository(db_session).create(alice.id, None, dto)  # name is NOT NULL
        db_session.rollback()

        assert db_session.query(Group).count() == 0


class TestGroupRepositoryDelete:

    def test_delete_returns_true(self, db_session):
        group, _, _ = _populated_group(db_session)

        assert GroupRepository(db_session).delete(group.id) is True

    def test_delete_removes_group_and_all_dependents(self, db_session):
        group, _, _ = _populated_group(db_session)

        GroupRepository(db_session).delete(group.id)

        assert db_session.query(Group).count() == 0
        assert db_session.query(GroupUser).count() == 0
        assert db_session.query(CandidatePool).count() == 0
        assert db_session.query(GroupAlbumHistory).count() == 0
        assert db_session.query(AlbumVote).count() == 0
        assert db_session.query(GroupUserAlbumHistory).count() == 0

    def test_delete_keeps_user_and_album(self, db_session):
        group, _, _ = _populated_group(db_session)

        GroupRepository(db_session).delete(group.id)

        assert db_session.query(User).count() == 1
        assert db_session.query(Album).count() == 1

    def test_delete_missing_group_raises_noresultfound(self, db_session):
        with pytest.raises(NoResultFound):
            GroupRepository(db_session).delete(999)


class TestGroupUserConstraints:

    def test_same_member_name_allowed_in_different_groups(self, db_session):
        # A user keeps the same display name in every group they belong to.
        alice = make_user(db_session, username="alice")
        first, second = make_group(db_session), make_group(db_session)

        make_group_user(db_session, alice, first, name="alice")
        make_group_user(db_session, alice, second, name="alice")

        assert db_session.query(GroupUser).filter(GroupUser.user_id == alice.id).count() == 2


class TestGroupRepositoryMembers:

    def test_add_member_inserts_row(self, db_session):
        alice = make_user(db_session, username="alice")
        group = make_group(db_session)

        membership = GroupRepository(db_session).add_member(group.id, alice.id, "alice", "member")

        assert (membership.group_id, membership.user_id, membership.name, membership.role) == (group.id, alice.id, "alice", "member")
        assert db_session.query(GroupUser).count() == 1

    def test_add_member_twice_raises_integrity_error(self, db_session):
        alice = make_user(db_session, username="alice")
        group = make_group(db_session)
        repo = GroupRepository(db_session)
        repo.add_member(group.id, alice.id, "alice", "member")

        with pytest.raises(IntegrityError):
            repo.add_member(group.id, alice.id, "alice", "member")

    def test_count_members_counts_only_that_group(self, db_session):
        group, other = make_group(db_session), make_group(db_session)
        for _ in range(2):
            make_group_user(db_session, make_user(db_session), group)
        make_group_user(db_session, make_user(db_session), other)

        assert GroupRepository(db_session).count_members(group.id) == 2

    def test_is_member(self, db_session):
        alice, bob = make_user(db_session), make_user(db_session)
        group = make_group(db_session)
        make_group_user(db_session, alice, group)
        repo = GroupRepository(db_session)

        assert repo.is_member(group.id, alice.id) is True
        assert repo.is_member(group.id, bob.id) is False

    def test_get_by_id_for_update_returns_group(self, db_session):
        group = make_group(db_session, name="lockme")

        assert GroupRepository(db_session).get_by_id_for_update(group.id).name == "lockme"

    def test_get_by_id_for_update_missing_raises_noresultfound(self, db_session):
        with pytest.raises(NoResultFound):
            GroupRepository(db_session).get_by_id_for_update(999)

    def test_remove_member_deletes_only_that_membership(self, db_session):
        alice, bob = make_user(db_session), make_user(db_session)
        group = make_group(db_session)
        make_group_user(db_session, alice, group)
        make_group_user(db_session, bob, group)

        assert GroupRepository(db_session).remove_member(group.id, alice.id) is True

        remaining = db_session.query(GroupUser).filter(GroupUser.group_id == group.id).all()
        assert [m.user_id for m in remaining] == [bob.id]

    def test_remove_member_keeps_user_and_group(self, db_session):
        alice = make_user(db_session)
        group = make_group(db_session)
        make_group_user(db_session, alice, group)

        GroupRepository(db_session).remove_member(group.id, alice.id)

        assert db_session.get(User, alice.id) is not None
        assert db_session.get(Group, group.id) is not None

    def test_remove_non_member_raises_noresultfound(self, db_session):
        alice = make_user(db_session)
        group = make_group(db_session)

        with pytest.raises(NoResultFound):
            GroupRepository(db_session).remove_member(group.id, alice.id)


class TestGroupRepositoryListForMember:

    def test_returns_only_groups_user_belongs_to(self, db_session):
        alice = make_user(db_session)
        mine, also_mine, not_mine = make_group(db_session), make_group(db_session), make_group(db_session)
        make_group_user(db_session, alice, mine)
        make_group_user(db_session, alice, also_mine)
        make_group_user(db_session, make_user(db_session), not_mine)

        groups = GroupRepository(db_session).list_for_member(alice.id)

        assert [g.id for g in groups] == [mine.id, also_mine.id]

    def test_owning_without_membership_is_not_listed(self, db_session):
        # Membership is defined by group_user; owner_id alone doesn't make someone a member.
        alice = make_user(db_session)
        make_group(db_session, owner=alice)

        assert GroupRepository(db_session).list_for_member(alice.id) == []

    def test_returns_empty_list_for_user_without_groups(self, db_session):
        assert GroupRepository(db_session).list_for_member(make_user(db_session).id) == []
