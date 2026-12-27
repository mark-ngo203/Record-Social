import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.timestamps import utc_now

if TYPE_CHECKING:
    from .album import Album
    from .candidate_nominator import CandidateNominator
    from .round import Round


class CandidatePool(Base):
    """An album nominated in a round. Who nominated it is in CandidateNominator."""

    __tablename__ = "candidate_pool"

    round_id: Mapped[int] = mapped_column(ForeignKey("rounds.id", ondelete="CASCADE"), primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="RESTRICT"), primary_key=True)

    # When the album was first nominated in this round. Breaks ties: the earliest album wins.
    nominated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    round: Mapped["Round"] = relationship(back_populates="candidates", foreign_keys=[round_id])
    album: Mapped["Album"] = relationship(back_populates="candidates")
    nominators: Mapped[list["CandidateNominator"]] = relationship(
        back_populates="candidate", cascade="all, delete-orphan", passive_deletes=True
    )
