"""
Factory helpers that insert fully-formed model instances into a test
session and return the refreshed ORM object.

All factories accept a `db` (SQLAlchemy Session) as the first argument so
they work with the transactional `db_session` fixture in conftest.py.
"""
import datetime as dt

from sqlalchemy.orm import Session

from app.models.album import Album
from app.models.album_vote import AlbumVote
from app.models.candidate_nominator import CandidateNominator
from app.models.candidate_pool import CandidatePool
from app.models.group import Group
from app.models.group_user import GroupUser
from app.models.round import Round
from app.models.timestamps import utc_now
from app.models.user import User

_user_counter = 0
_group_counter = 0
_album_counter = 0


def _next(counter_name: str) -> int:
    """Return a monotonically increasing integer per counter name."""
    import tests.factories as _self
    attr = f"_{counter_name}_counter"
    value = getattr(_self, attr) + 1
    setattr(_self, attr, value)
    return value


def make_user(
    db: Session,
    *,
    username: str | None = None,
    role: str = "user",
) -> User:
    n = _next("user")
    user = User(
        username=username or f"user{n:04d}",
        role=role,
    )
    db.add(user)
    db.flush()
    db.refresh(user)
    return user


def make_group(
    db: Session,
    *,
    name: str | None = None,
    owner: User | None = None,
    max_members: int = 5,
    album_event_duration: str = "weekly",
) -> Group:
    n = _next("group")
    owner = owner or make_user(db)
    group = Group(
        name=name or f"group{n:04d}",
        owner_id=owner.id,
        max_members=max_members,
        album_event_duration=album_event_duration,
    )
    db.add(group)
    db.flush()
    db.refresh(group)
    return group


def make_album(
    db: Session,
    *,
    title: str | None = None,
    artist: str = "Test Artist",
    release_date: dt.datetime | None = None,
    cover_art: str = "https://example.com/cover.jpg",
) -> Album:
    n = _next("album")
    album = Album(
        title=title or f"Album {n:04d}",
        artist=artist,
        release_date=release_date or dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc),
        cover_art=cover_art,
    )
    db.add(album)
    db.flush()
    db.refresh(album)
    return album


def make_group_user(
    db: Session,
    user: User,
    group: Group,
    *,
    name: str | None = None,
    role: str = "member",
) -> GroupUser:
    gu = GroupUser(
        user_id=user.id,
        group_id=group.id,
        name=name or f"member_{user.id}_{group.id}",
        role=role,
    )
    db.add(gu)
    db.flush()
    db.refresh(gu)
    return gu


def make_round(
    db: Session,
    group: Group,
    *,
    voting: bool = False,
) -> Round:
    """An open round: in its nominating period, or in its voting period with `voting=True`."""
    now = utc_now()
    opened_at = now - dt.timedelta(days=4) if voting else now
    round_ = Round(
        group_id=group.id,
        opened_at=opened_at,
        voting_starts_at=opened_at + dt.timedelta(days=3),
    )
    db.add(round_)
    db.flush()
    db.refresh(round_)
    return round_


def make_candidate_pool(
    db: Session,
    round_: Round,
    album: Album,
) -> CandidatePool:
    cp = CandidatePool(round_id=round_.id, album_id=album.id)
    db.add(cp)
    db.flush()
    db.refresh(cp)
    return cp


def make_nominator(
    db: Session,
    round_: Round,
    album: Album,
    user: User,
) -> CandidateNominator:
    nominator = CandidateNominator(
        round_id=round_.id, album_id=album.id, user_id=user.id, group_id=round_.group_id
    )
    db.add(nominator)
    db.flush()
    db.refresh(nominator)
    return nominator


def make_vote(
    db: Session,
    round_: Round,
    album: Album,
    user: User,
) -> AlbumVote:
    vote = AlbumVote(round_id=round_.id, album_id=album.id, user_id=user.id, group_id=round_.group_id)
    db.add(vote)
    db.flush()
    db.refresh(vote)
    return vote


def close_round(db: Session, round_: Round, winner: Album) -> Round:
    round_.closed_at = utc_now()
    round_.winning_album_id = winner.id
    db.flush()
    db.refresh(round_)
    return round_
