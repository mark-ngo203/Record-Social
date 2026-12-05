from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.group import Group
from app.models.group_user import GroupUser
from app.schemas.group_dto import (
    GroupAddUserRequest,
    GroupCreateRequest,
    GroupUpdateRequest,
)


class GroupRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, owner_id: int, owner_name: str, group_model: GroupCreateRequest) -> Group:
        """Insert the group and its owner's membership in one commit, so neither can exist without the other."""
        db_group = Group(
            name = group_model.name,
            owner_id = owner_id,
            max_members = group_model.max_members,
            album_event_duration = group_model.album_event_duration,
            members = [GroupUser(user_id = owner_id, name = owner_name, role = "owner")],
        )

        self.db.add(db_group)
        self.db.commit()
        self.db.refresh(db_group)

        return db_group

    def get_by_id(self, group_id: int) -> Group:
        group = self.db.query(Group).filter(Group.id == group_id).one()

        return group

    def get_by_id_for_update(self, group_id: int) -> Group:
        """Load the group and lock its row until the transaction ends.

        Serializes concurrent joins, so a capacity check followed by an insert can't overshoot max_members.
        """
        return self.db.execute(select(Group).where(Group.id == group_id).with_for_update()).scalar_one()

    def list_for_member(self, user_id: int) -> list[Group]:
        """Groups the user has a membership row for, in one query (no per-group lookups)."""
        return list(
            self.db.execute(
                select(Group)
                .join(GroupUser, GroupUser.group_id == Group.id)
                .where(GroupUser.user_id == user_id)
                .order_by(Group.id)
            ).scalars()
        )

    def update(self, group_id: int, group_data: GroupUpdateRequest) -> Group:
        db_group = self.get_by_id(group_id)

        update_data = group_data.model_dump(exclude_unset=True, exclude={"id", "user_id"})

        # The DTO's new_owner_id maps to the owner_id column
        if "new_owner_id" in update_data:
            update_data["owner_id"] = update_data.pop("new_owner_id")

        for key, value in update_data.items():
            setattr(db_group, key, value)

        self.db.commit()
        self.db.refresh(db_group)

        return db_group

    def delete(self, group_id: int) -> bool:
        db_group = self.get_by_id(group_id)

        self.db.delete(db_group)
        self.db.commit()

        return True

    def add_user(self, group_id: int, user_data: GroupAddUserRequest) -> GroupUser:
        db_group_user = GroupUser(
            group_id = group_id,
            user_id = user_data.add_user_id,
            role = user_data.role,
        )

        self.db.add(db_group_user)
        self.db.commit()
        self.db.refresh(db_group_user)

        return db_group_user

    def count_members(self, group_id: int) -> int:
        return self.db.execute(
            select(func.count()).select_from(GroupUser).where(GroupUser.group_id == group_id)
        ).scalar_one()

    def is_member(self, group_id: int, user_id: int) -> bool:
        return self.db.get(GroupUser, {"user_id": user_id, "group_id": group_id}) is not None

    def add_member(self, group_id: int, user_id: int, name: str, role: str) -> GroupUser:
        db_group_user = GroupUser(
            group_id = group_id,
            user_id = user_id,
            name = name,
            role = role,
        )

        self.db.add(db_group_user)
        self.db.commit()
        self.db.refresh(db_group_user)

        return db_group_user

    def get_member(self, group_id: int, user_id: int) -> GroupUser:
        return self.db.execute(
            select(GroupUser).where(GroupUser.group_id == group_id, GroupUser.user_id == user_id)
        ).scalar_one()

    def remove_member(self, group_id: int, user_id: int) -> bool:
        db_group_user = self.get_member(group_id, user_id)

        self.db.delete(db_group_user)
        self.db.commit()

        return True
