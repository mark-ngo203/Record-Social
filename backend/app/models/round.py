import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.timestamps import utc_now

if TYPE_CHECKING:
    from .candidate_pool import CandidatePool
    from .group import Group


class Round(Base):
    """One round of a group choosing an album.

    Until `voting_starts_at` members nominate albums. After it they listen and vote, until the round is closed.
    """

    __tablename__ = "rounds"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)

    # Stored with a time zone because the app compares them with the current time to decide what is allowed.
    opened_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Saved when the round opens, so changing the group's nominating_days never moves an open round.
    voting_starts_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))

    winning_album_id: Mapped[int | None] = mapped_column()

    group: Mapped["Group"] = relationship(back_populates="rounds")
    candidates: Mapped[list["CandidatePool"]] = relationship(
        back_populates="round",
        cascade="all, delete-orphan",
        passive_deletes=True,
        foreign_keys="CandidatePool.round_id",
    )

    __table_args__ = (
        Index("uq_rounds_one_open_per_group", "group_id", unique=True, postgresql_where=text("closed_at IS NULL")),
        # Lets votes and nominators reference a round together with its group.
        UniqueConstraint("id", "group_id", name="uq_rounds_id_group_id"),
        # The winner must be in this round's own pool. No ondelete: a winner can't be removed from the pool, while
        # deleting the round removes both. use_alter because the two tables reference each other.
        ForeignKeyConstraint(
            ["id", "winning_album_id"],
            ["candidate_pool.round_id", "candidate_pool.album_id"],
            name="fk_rounds_winner_in_pool",
            use_alter=True,
        ),
        CheckConstraint("voting_starts_at > opened_at", name="ck_rounds_voting_after_opening"),
        CheckConstraint("closed_at IS NULL OR closed_at >= voting_starts_at", name="ck_rounds_closed_after_voting"),
        CheckConstraint("(closed_at IS NULL) = (winning_album_id IS NULL)", name="ck_rounds_closed_has_winner"),
    )
