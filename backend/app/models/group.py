import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.timestamps import utc_now

if TYPE_CHECKING:
    from .group_user import GroupUser
    from .round import Round

class Group(Base):

    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(unique=True, index=True)

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    max_members: Mapped[int] = mapped_column()
    album_event_duration: Mapped[str] = mapped_column(String(20))
    # How many days a round takes nominations before voting starts.
    nominating_days: Mapped[int] = mapped_column(server_default=text("3"))

    created_at: Mapped[dt.datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[dt.datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    members: Mapped[list["GroupUser"]] = relationship(back_populates="group", cascade="all, delete-orphan", passive_deletes=True)
    rounds: Mapped[list["Round"]] = relationship(back_populates="group", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (CheckConstraint("nominating_days >= 1", name="ck_groups_nominating_days"),)
