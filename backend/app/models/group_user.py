from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from .group import Group
    from .user import User

class GroupUser(Base):

    __tablename__ = "group_user"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)

    # Display name inside the group. Not unique: the same user keeps their name in every group they join.
    # One membership per user per group is enforced by the (user_id, group_id) primary key.
    name: Mapped[str] = mapped_column()
    role: Mapped[str] = mapped_column(String(20))

    user: Mapped["User"] = relationship(back_populates="groups")
    group: Mapped["Group"] = relationship(back_populates="members")
