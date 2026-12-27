"""The database itself enforces the rules of a round, so concurrent requests can't break them."""
import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Album, AlbumVote, CandidateNominator, CandidatePool, Group, GroupUser, Round, User
from app.repositories.group_repository import GroupRepository
from app.repositories.user_repository import UserRepository
from tests.factories import (
    close_round,
    make_album,
    make_candidate_pool,
    make_group,
    make_group_user,
    make_nominator,
    make_round,
    make_user,
    make_vote,
)


@contextmanager
def refused_by(db: Session, constraint: str) -> Iterator[None]:
    """The block must fail on this exact constraint. The session stays usable afterwards."""
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        yield
    assert error.value.orig.diag.constraint_name == constraint


@pytest.fixture
def group(db_session: Session) -> Group:
    owner = make_user(db_session)
    group = make_group(db_session, owner=owner)
    make_group_user(db_session, owner, group, role="owner")
    return group


@pytest.fixture
def member(db_session: Session, group: Group) -> User:
    member = make_user(db_session)
    make_group_user(db_session, member, group)
    return member


@pytest.fixture
def outsider(db_session: Session) -> User:
    """A member of another group, not of `group`."""
    outsider = make_user(db_session)
    make_group_user(db_session, outsider, make_group(db_session))
    return outsider


@pytest.fixture
def album(db_session: Session) -> Album:
    return make_album(db_session)


class TestRounds:

    def test_group_cannot_have_two_open_rounds(self, db_session: Session, group: Group) -> None:
        make_round(db_session, group)

        with refused_by(db_session, "uq_rounds_one_open_per_group"):
            make_round(db_session, group)

    def test_two_groups_can_each_have_an_open_round(self, db_session: Session, group: Group) -> None:
        make_round(db_session, group)
        make_round(db_session, make_group(db_session))

        assert db_session.query(Round).filter(Round.closed_at.is_(None)).count() == 2

    def test_voting_cannot_start_before_the_round_opens(self, db_session: Session, group: Group) -> None:
        round_ = make_round(db_session, group)

        with refused_by(db_session, "ck_rounds_voting_after_opening"):
            round_.voting_starts_at = round_.opened_at - dt.timedelta(days=1)
            db_session.flush()

    def test_round_cannot_close_during_nominating(self, db_session: Session, group: Group, album: Album) -> None:
        round_ = make_round(db_session, group)
        make_candidate_pool(db_session, round_, album)

        with refused_by(db_session, "ck_rounds_closed_after_voting"):
            close_round(db_session, round_, album)

    def test_round_cannot_close_without_a_winner(self, db_session: Session, group: Group) -> None:
        round_ = make_round(db_session, group, voting=True)

        with refused_by(db_session, "ck_rounds_closed_has_winner"):
            round_.closed_at = dt.datetime.now(dt.timezone.utc)
            db_session.flush()

    def test_open_round_cannot_have_a_winner(self, db_session: Session, group: Group, album: Album) -> None:
        round_ = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, round_, album)

        with refused_by(db_session, "ck_rounds_closed_has_winner"):
            round_.winning_album_id = album.id
            db_session.flush()

    def test_winner_must_be_in_the_rounds_own_pool(self, db_session: Session, group: Group, album: Album) -> None:
        round_ = make_round(db_session, group, voting=True)
        other_round = make_round(db_session, make_group(db_session))
        make_candidate_pool(db_session, other_round, album)

        with refused_by(db_session, "fk_rounds_winner_in_pool"):
            close_round(db_session, round_, album)

    def test_same_album_can_win_two_rounds(self, db_session: Session, group: Group, album: Album) -> None:
        for _ in range(2):
            round_ = make_round(db_session, group, voting=True)
            make_candidate_pool(db_session, round_, album)
            close_round(db_session, round_, album)

        assert db_session.query(Round).filter_by(group_id=group.id, winning_album_id=album.id).count() == 2

    def test_changing_nominating_days_does_not_move_an_open_round(self, db_session: Session, group: Group) -> None:
        round_ = make_round(db_session, group)
        voting_starts_at = round_.voting_starts_at

        group.nominating_days = 1
        db_session.flush()
        db_session.refresh(round_)

        assert round_.voting_starts_at == voting_starts_at


class TestNominatingDays:

    def test_defaults_to_three(self, group: Group) -> None:
        assert group.nominating_days == 3

    def test_must_be_at_least_one(self, db_session: Session, group: Group) -> None:
        with refused_by(db_session, "ck_groups_nominating_days"):
            group.nominating_days = 0
            db_session.flush()


class TestNominations:

    def test_album_is_in_a_rounds_pool_once(self, db_session: Session, group: Group, album: Album) -> None:
        round_ = make_round(db_session, group)
        make_candidate_pool(db_session, round_, album)
        db_session.expunge_all()

        with refused_by(db_session, "candidate_pool_pkey"):
            make_candidate_pool(db_session, round_, album)

    def test_two_members_can_nominate_the_same_album(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        owner = db_session.get(User, group.owner_id)
        round_ = make_round(db_session, group)
        candidate = make_candidate_pool(db_session, round_, album)

        make_nominator(db_session, round_, album, owner)
        make_nominator(db_session, round_, album, member)

        assert {n.user_id for n in candidate.nominators} == {owner.id, member.id}

    def test_member_nominates_an_album_once(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group)
        make_candidate_pool(db_session, round_, album)
        make_nominator(db_session, round_, album, member)
        db_session.expunge_all()

        with refused_by(db_session, "candidate_nominators_pkey"):
            make_nominator(db_session, round_, album, member)

    def test_non_member_cannot_nominate(
        self, db_session: Session, group: Group, outsider: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group)
        make_candidate_pool(db_session, round_, album)

        with refused_by(db_session, "candidate_nominators_user_id_group_id_fkey"):
            make_nominator(db_session, round_, album, outsider)

    def test_membership_of_another_group_does_not_count(
        self, db_session: Session, group: Group, outsider: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group)
        make_candidate_pool(db_session, round_, album)
        other_group_id = db_session.query(GroupUser).filter_by(user_id=outsider.id).one().group_id

        with refused_by(db_session, "candidate_nominators_round_id_group_id_fkey"):
            db_session.add(CandidateNominator(
                round_id=round_.id, album_id=album.id, user_id=outsider.id, group_id=other_group_id
            ))
            db_session.flush()


class TestVotes:

    def test_member_votes_once_per_round(self, db_session: Session, group: Group, member: User, album: Album) -> None:
        round_ = make_round(db_session, group, voting=True)
        other_album = make_album(db_session)
        make_candidate_pool(db_session, round_, album)
        make_candidate_pool(db_session, round_, other_album)
        make_vote(db_session, round_, album, member)
        db_session.expunge_all()

        with refused_by(db_session, "album_votes_pkey"):
            make_vote(db_session, round_, other_album, member)

    def test_album_must_be_in_the_rounds_own_pool(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group, voting=True)
        other_round = make_round(db_session, make_group(db_session), voting=True)
        make_candidate_pool(db_session, other_round, album)

        with refused_by(db_session, "album_votes_round_id_album_id_fkey"):
            make_vote(db_session, round_, album, member)

    def test_non_member_cannot_vote(self, db_session: Session, group: Group, outsider: User, album: Album) -> None:
        round_ = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, round_, album)

        with refused_by(db_session, "album_votes_user_id_group_id_fkey"):
            make_vote(db_session, round_, album, outsider)

    def test_membership_of_another_group_does_not_count(
        self, db_session: Session, group: Group, outsider: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, round_, album)
        other_group_id = db_session.query(GroupUser).filter_by(user_id=outsider.id).one().group_id

        with refused_by(db_session, "album_votes_round_id_group_id_fkey"):
            db_session.add(AlbumVote(
                round_id=round_.id, album_id=album.id, user_id=outsider.id, group_id=other_group_id
            ))
            db_session.flush()

    def test_album_with_votes_cannot_leave_the_pool(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group, voting=True)
        candidate = make_candidate_pool(db_session, round_, album)
        make_vote(db_session, round_, album, member)

        with refused_by(db_session, "album_votes_round_id_album_id_fkey"):
            db_session.delete(candidate)
            db_session.flush()


class TestLeavingAndDeleting:

    def test_leaving_removes_votes_and_nominations_but_keeps_albums_and_winners(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        closed = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, closed, album)
        make_vote(db_session, closed, album, member)
        close_round(db_session, closed, album)
        current = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, current, album)
        make_nominator(db_session, current, album, member)
        make_vote(db_session, current, album, member)

        GroupRepository(db_session).remove_member(group.id, member.id)
        db_session.expire_all()

        assert db_session.query(AlbumVote).count() == 0
        assert db_session.query(CandidateNominator).count() == 0
        assert db_session.query(CandidatePool).count() == 2
        assert closed.winning_album_id == album.id

    def test_leaving_one_group_keeps_votes_in_another(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        other_group = make_group(db_session)
        make_group_user(db_session, member, other_group)
        for g in (group, other_group):
            round_ = make_round(db_session, g, voting=True)
            make_candidate_pool(db_session, round_, album)
            make_vote(db_session, round_, album, member)

        GroupRepository(db_session).remove_member(group.id, member.id)

        assert [v.group_id for v in db_session.query(AlbumVote)] == [other_group.id]

    def test_leaving_and_rejoining_gives_one_vote(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, round_, album)
        first_vote = make_vote(db_session, round_, album, member)
        repo = GroupRepository(db_session)

        repo.remove_member(group.id, member.id)
        db_session.expunge(first_vote)
        assert db_session.query(AlbumVote).count() == 0
        repo.add_member(group.id, member.id, member.username, "member")
        make_vote(db_session, round_, album, member)

        assert db_session.query(AlbumVote).filter_by(round_id=round_.id, user_id=member.id).count() == 1

    def test_deleting_an_account_removes_its_votes_and_nominations(
        self, db_session: Session, group: Group, member: User, album: Album
    ) -> None:
        round_ = make_round(db_session, group, voting=True)
        make_candidate_pool(db_session, round_, album)
        make_nominator(db_session, round_, album, member)
        make_vote(db_session, round_, album, member)

        UserRepository(db_session).delete(member.id)

        assert db_session.query(AlbumVote).count() == 0
        assert db_session.query(CandidateNominator).count() == 0
        assert db_session.query(CandidatePool).count() == 1
