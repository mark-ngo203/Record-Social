from typing import TYPE_CHECKING

from sqlalchemy import ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from .candidate_pool import CandidatePool


class CandidateNominator(Base):
    """A member who nominated an album in a round. Several members can nominate the same album."""

    __tablename__ = "candidate_nominators"

    round_id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column()

    candidate: Mapped["CandidatePool"] = relationship(back_populates="nominators")

    __table_args__ = (
        ForeignKeyConstraint(
            ["round_id", "album_id"],
            ["candidate_pool.round_id", "candidate_pool.album_id"],
            ondelete="CASCADE",
        ),
        # Together these allow only members of the round's own group, and remove the row when the member leaves.
        ForeignKeyConstraint(["round_id", "group_id"], ["rounds.id", "rounds.group_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["user_id", "group_id"], ["group_user.user_id", "group_user.group_id"], ondelete="CASCADE"
        ),
    )
