import logging

from sqlalchemy.exc import IntegrityError, NoResultFound

from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.group_exceptions import (
    AlreadyGroupMemberError,
    DuplicateGroupNameException,
    GroupFullError,
    GroupNotFoundError,
    NotGroupMemberError,
)
from app.models.user import User
from app.repositories.group_repository import GroupRepository
from app.schemas.group_dto import (
    GroupCreateRequest,
    GroupCreateResponse,
    GroupMembershipResponse,
    GroupResponse,
)

logger = logging.getLogger("group_service")

class GroupService:
    def __init__(self, repo: GroupRepository):
        self.repo = repo

    def create_group(self, actor: User, group_dto: GroupCreateRequest) -> GroupCreateResponse:
        try:
            # The owner always comes from the authenticated user, never the request body (mass assignment).
            group = self.repo.create(actor.id, actor.username, group_dto)
            logger.info("Created group", extra={"group id": group.id, "group name": group.name, "owner id": group.owner_id, "created at": group.created_at})
            group_response = GroupCreateResponse.model_validate(group)

            return group_response
        except IntegrityError as e:
            self.repo.db.rollback()
            logger.warning("Group name already exists", extra={"error": str(e)})
            raise DuplicateGroupNameException(group_dto.name)

    def get_group(self, group_id: int) -> GroupResponse:
        try:
            group = self.repo.get_by_id(group_id)
            logger.info("Retrieved group", extra={"group id": group.id, "group name": group.name, "owner id": group.owner_id, "created at": group.created_at})
            group_response = GroupResponse.model_validate(group)

            return group_response
        except NoResultFound:
            logger.warning("Group not found", extra={"group id": group_id})
            raise GroupNotFoundError(group_id)

    def list_my_groups(self, actor: User) -> list[GroupResponse]:
        """Groups the acting user is a member of. Always scoped to the caller, never to a user id from the request."""
        groups = self.repo.list_for_member(actor.id)
        logger.info("Listed groups for member", extra={"actor id": actor.id, "group count": len(groups)})
        return [GroupResponse.model_validate(group) for group in groups]

    def _authorize_owner(self, actor: User, group_id: int) -> None:
        """Authorization rule: only the group's owner may perform this action.

        Resource-based: the owner lives on the group row, so load it first.
        Not found (404) is decided before not allowed (403).
        """
        try:
            group = self.repo.get_by_id(group_id)
        except NoResultFound:
            logger.warning("Group not found", extra={"group id": group_id, "actor id": actor.id})
            raise GroupNotFoundError(group_id)

        if group.owner_id != actor.id:
            logger.warning("Permission denied", extra={"group id": group_id, "actor id": actor.id, "owner id": group.owner_id})
            raise PermissionDeniedError("Only the group owner can perform this action")

    def delete_group(self, actor: User, group_id: int) -> bool:
        self._authorize_owner(actor, group_id)
        try:
            deleted = self.repo.delete(group_id)
            logger.info("Deleted group", extra={"group id": group_id, "deleted": deleted})
            return deleted
        except NoResultFound:
            logger.warning("Group not found for deletion", extra={"group id": group_id})
            raise GroupNotFoundError(group_id)

    def join_group(self, actor: User, group_id: int) -> GroupMembershipResponse:
        """Add the acting user to the group. The member is always the caller, never taken from the request."""
        try:
            # Locks the group row so concurrent joins can't both pass the capacity check.
            group = self.repo.get_by_id_for_update(group_id)
        except NoResultFound:
            logger.warning("Group not found", extra={"group id": group_id, "actor id": actor.id})
            raise GroupNotFoundError(group_id)

        if self.repo.is_member(group_id, actor.id):
            self.repo.db.rollback()  # release the row lock
            logger.warning("User already a member of group", extra={"group id": group_id, "actor id": actor.id})
            raise AlreadyGroupMemberError(group_id)

        if self.repo.count_members(group_id) >= group.max_members:
            self.repo.db.rollback()  # release the row lock
            logger.warning("Group is full", extra={"group id": group_id, "actor id": actor.id, "max members": group.max_members})
            raise GroupFullError(group_id)

        try:
            # Always "member": the owner's membership is created together with the group.
            membership = self.repo.add_member(group_id, actor.id, actor.username, "member")
        except IntegrityError as e:
            # Backstop for the (user_id, group_id) primary key if the checks above were bypassed.
            self.repo.db.rollback()
            logger.warning("User already a member of group", extra={"group id": group_id, "actor id": actor.id, "error": str(e)})
            raise AlreadyGroupMemberError(group_id)

        logger.info("User joined group", extra={"group id": group_id, "user id": actor.id})
        return GroupMembershipResponse.model_validate(membership)

    def leave_group(self, actor: User, group_id: int) -> None:
        """Remove the acting user from the group. The owner can't leave; they delete the group instead."""
        try:
            group = self.repo.get_by_id(group_id)
        except NoResultFound:
            logger.warning("Group not found", extra={"group id": group_id, "actor id": actor.id})
            raise GroupNotFoundError(group_id)

        if group.owner_id == actor.id:
            logger.warning("Owner attempted to leave group", extra={"group id": group_id, "actor id": actor.id})
            raise PermissionDeniedError("The group owner cannot leave the group")

        try:
            self.repo.remove_member(group_id, actor.id)
        except NoResultFound:
            logger.warning("User not a member of group", extra={"group id": group_id, "actor id": actor.id})
            raise NotGroupMemberError(group_id)

        logger.info("User left group", extra={"group id": group_id, "user id": actor.id})
