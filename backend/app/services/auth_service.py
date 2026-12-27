import logging

from app.core.security import DUMMY_PASSWORD_HASH, AccessTokenClaims, create_access_token, verify_password
from app.exceptions.auth_exceptions import InvalidCredentialsError
from app.models.user import User
from app.repositories.revoked_token_repository import RevokedTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth_dto import Token

logger = logging.getLogger("auth_service")


class AuthService:
    def __init__(self, repo: UserRepository, revoked_token_repo: RevokedTokenRepository):
        self.repo = repo
        self.revoked_token_repo = revoked_token_repo

    def authenticate(self, username: str, password: str) -> User:
        user = self.repo.get_by_username(username)

        if user is None or user.password_hash is None:
            # Burn the same Argon2 time as a real check so timing doesn't reveal the username is unknown.
            verify_password(password, DUMMY_PASSWORD_HASH)
            logger.warning("Login failed", extra={"username": username})
            raise InvalidCredentialsError()

        if not verify_password(password, user.password_hash):
            logger.warning("Login failed", extra={"username": username})
            raise InvalidCredentialsError()

        return user

    def login(self, username: str, password: str) -> Token:
        user = self.authenticate(username, password)
        logger.info("Login succeeded", extra={"user id": user.id})
        return Token(access_token=create_access_token(user.id))

    def logout(self, claims: AccessTokenClaims) -> None:
        """End the login this token belongs to. The user's other logins keep working."""
        self.revoked_token_repo.create(claims.jti, claims.expires_at)
        logger.info("Logout succeeded", extra={"user id": claims.user_id})
