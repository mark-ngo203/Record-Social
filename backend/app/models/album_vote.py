from sqlalchemy import ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class AlbumVote(Base):

    __tablename__ = "album_votes"

    # The primary key allows one vote per user per round.
    round_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column()
    album_id: Mapped[int] = mapped_column()

    __table_args__ = (
        # Together these allow only members of the round's own group, and remove the vote when the member leaves.
        ForeignKeyConstraint(["round_id", "group_id"], ["rounds.id", "rounds.group_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["user_id", "group_id"], ["group_user.user_id", "group_user.group_id"], ondelete="CASCADE"
        ),
        # The album must be in this round's pool. No ondelete: an album with votes can't be removed from the pool.
        # Postgres checks this after the cascades have run, so deleting the round can still remove both.
        ForeignKeyConstraint(["round_id", "album_id"], ["candidate_pool.round_id", "candidate_pool.album_id"]),
    )
