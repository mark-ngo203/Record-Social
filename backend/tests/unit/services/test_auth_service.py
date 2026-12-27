"""
Unit tests for AuthService. The repository is mocked, so no database is needed.
"""
import datetime as dt
from unittest.mock import MagicMock, patch

import jwt
import pytest

from app.core.config import config
from app.core.security import DUMMY_PASSWORD_HASH, AccessTokenClaims, hash_password
from app.exceptions.auth_exceptions import InvalidCredentialsError
from app.schemas.auth_dto import Token
from app.services.auth_service import AuthService

PASSWORD = "correct-horse-battery"
STORED_HASH = hash_password(PASSWORD)


def _mock_user(id: int = 7, password_hash: str | None = STORED_HASH) -> MagicMock:
    user = MagicMock()
    user.id = id
    user.password_hash = password_hash
    return user


def _make_service(user: MagicMock | None) -> tuple[AuthService, MagicMock]:
    repo = MagicMock()
    repo.get_by_username.return_value = user
    return AuthService(repo, MagicMock()), repo


class TestAuthenticate:
    def test_returns_user_for_correct_password(self):
        user = _mock_user()
        service, repo = _make_service(user)

        assert service.authenticate("alice", PASSWORD) is user
        repo.get_by_username.assert_called_once_with("alice")

    def test_wrong_password_raises(self):
        service, _ = _make_service(_mock_user())

        with pytest.raises(InvalidCredentialsError):
            service.authenticate("alice", "wrong-password")

    def test_unknown_username_raises(self):
        service, _ = _make_service(None)

        with pytest.raises(InvalidCredentialsError):
            service.authenticate("ghost", PASSWORD)

    def test_user_without_password_raises(self):
        service, _ = _make_service(_mock_user(password_hash=None))

        with pytest.raises(InvalidCredentialsError):
            service.authenticate("alice", PASSWORD)

    def test_unknown_and_wrong_password_have_identical_messages(self):
        unknown, _ = _make_service(None)
        wrong, _ = _make_service(_mock_user())

        with pytest.raises(InvalidCredentialsError) as e1:
            unknown.authenticate("ghost", PASSWORD)
        with pytest.raises(InvalidCredentialsError) as e2:
            wrong.authenticate("alice", "wrong-password")

        assert str(e1.value) == str(e2.value)

    def test_unknown_username_still_runs_password_hash_against_dummy(self):
        # Timing protection: the "no such user" path must do the same Argon2 work.
        service, _ = _make_service(None)

        with (
            patch("app.services.auth_service.verify_password", return_value=False) as mock_verify,
            pytest.raises(InvalidCredentialsError),
        ):
            service.authenticate("ghost", PASSWORD)

        mock_verify.assert_called_once_with(PASSWORD, DUMMY_PASSWORD_HASH)


class TestLogin:
    def test_returns_bearer_token_for_user(self):
        service, _ = _make_service(_mock_user(id=7))

        token = service.login("alice", PASSWORD)

        assert isinstance(token, Token)
        assert token.token_type == "bearer"
        claims = jwt.decode(token.access_token, config.JWT_SECRET_KEY, algorithms=[config.JWT_ALGORITHM])
        assert claims["sub"] == "7"

    def test_bad_credentials_propagate(self):
        service, _ = _make_service(None)

        with pytest.raises(InvalidCredentialsError):
            service.login("ghost", PASSWORD)


class TestLogout:
    def test_revokes_the_token_until_it_expires(self):
        revoked_token_repo = MagicMock()
        service = AuthService(MagicMock(), revoked_token_repo)
        expires_at = dt.datetime(2030, 1, 1, tzinfo=dt.timezone.utc)

        service.logout(AccessTokenClaims(user_id=7, jti="a" * 32, expires_at=expires_at))

        revoked_token_repo.create.assert_called_once_with("a" * 32, expires_at)
