import logging

from sqlalchemy.exc import IntegrityError, NoResultFound

from app.core.security import hash_password
from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.user_exceptions import (
    DuplicateUsernameException,
    UserNotFoundError,
    UserOwnsGroupsError,
)
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user_dto import (
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
    UserUpdateResponse,
)

logger = logging.getLogger("user_service")

class UserService:
    def __init__(self, repo: UserRepository):
        self.repo = repo

    def create_user(self, user_dto: UserCreateRequest) -> UserResponse:
        try:
            # Hash here so the plain password never leaves the service layer.
            password_hash = hash_password(user_dto.password.get_secret_value())
            user = self.repo.create(user_dto.username, password_hash)
            logger.info("Created user", extra={"user id": user.id, "username": user.username, "created at": user.created_at})
            user_response = UserResponse.model_validate(user)

            return user_response
        except IntegrityError as e:
            self.repo.db.rollback()
            logger.warning("Username already exists", extra={"error": str(e)})
            raise DuplicateUsernameException(user_dto.username)

    def get_user(self, user_id: int) -> UserResponse:
        try:
            user = self.repo.get_by_id(user_id)
            logger.info("Retrieved user", extra={"user id": user.id, "username": user.username, "created at": user.created_at})
            user_response = UserResponse.model_validate(user)

            return user_response
        except NoResultFound:
            logger.warning("User not found", extra={"user id": user_id})
            raise UserNotFoundError(user_id)

    def _authorize_self(self, actor: User, user_id: int) -> None:
        """Authorization rule: users may only modify their own account.

        Checks existence first (404) and ownership second (403), matching the order
        authenticate (401) -> exists (404) -> allowed (403).
        """
        try:
            self.repo.get_by_id(user_id)
        except NoResultFound:
            logger.warning("User not found", extra={"user id": user_id, "actor id": actor.id})
            raise UserNotFoundError(user_id)

        if actor.id != user_id:
            logger.warning("Permission denied", extra={"user id": user_id, "actor id": actor.id})
            raise PermissionDeniedError("You can only modify your own account")

    def update_user(self, actor: User, user_id: int, user_dto: UserUpdateRequest) -> UserUpdateResponse:
        self._authorize_self(actor, user_id)
        try:
            user = self.repo.update(user_id, user_dto)
            logger.info("Updated user", extra={"user id": user.id, "username": user.username, "updated at": user.updated_at})
            user_response = UserUpdateResponse.model_validate(user)

            return user_response
        except NoResultFound:
            logger.warning("User not found for update", extra={"user id": user_id})
            raise UserNotFoundError(user_id)
        except IntegrityError as e:
            self.repo.db.rollback()
            logger.warning("Username already exists on update", extra={"error": str(e)})
            raise DuplicateUsernameException(user_dto.username)

    def delete_user(self, actor: User, user_id: int) -> bool:
        self._authorize_self(actor, user_id)
        try:
            deleted = self.repo.delete(user_id)
            logger.info("Deleted user", extra={"user id": user_id, "deleted": deleted})
            return deleted
        except NoResultFound:
            logger.warning("User not found for deletion", extra={"user id": user_id})
            raise UserNotFoundError(user_id)
        except IntegrityError as e:
            # groups.owner_id still points at this user. Deleting the groups too would wipe other members' data.
            self.repo.db.rollback()
            logger.warning("User still owns groups", extra={"user id": user_id, "error": str(e)})
            raise UserOwnsGroupsError(user_id)
