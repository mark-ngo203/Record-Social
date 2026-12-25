"""
Unit tests for UserService.

The repository layer is replaced with a MagicMock so these tests verify
only the orchestration, response-DTO mapping, and error-handling logic
that lives inside UserService itself — no database is involved.
"""
import datetime as dt
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.core.security import verify_password
from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.user_exceptions import UserNotFoundError, UserOwnsGroupsError
from app.schemas.user_dto import (
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
    UserUpdateResponse,
)
from app.services.user_service import UserService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NOW = dt.datetime(2024, 1, 15, 12, 0, 0, tzinfo=dt.timezone.utc)
PASSWORD = "correct-horse-battery"


def _mock_user(id: int = 1, username: str = "testuser") -> MagicMock:
    """Return a MagicMock that looks enough like a User ORM object for
    Pydantic's model_validate(...) to produce a real DTO from it."""
    user = MagicMock()
    user.id = id
    user.username = username
    user.created_at = _NOW
    user.updated_at = _NOW
    user.role = "user"
    user.password_hash = None
    user.email = None
    return user


def _make_service(repo: MagicMock | None = None) -> tuple[UserService, MagicMock]:
    repo = repo or MagicMock()
    service = UserService(repo)
    return service, repo


# ---------------------------------------------------------------------------
# create_user()
# ---------------------------------------------------------------------------

class TestUserServiceCreateUser:

    def test_returns_user_response_on_success(self):
        service, repo = _make_service()
        repo.create.return_value = _mock_user(id=1, username="alice")

        result = service.create_user(UserCreateRequest(username="alice", password=SecretStr(PASSWORD)))

        assert isinstance(result, UserResponse)
        assert result.id == 1
        assert result.username == "alice"

    def test_response_contains_created_at(self):
        service, repo = _make_service()
        repo.create.return_value = _mock_user()

        result = service.create_user(UserCreateRequest(username="alice", password=SecretStr(PASSWORD)))

        assert result.created_at == _NOW

    def test_passes_username_and_hash_to_repo_not_plain_password(self):
        service, repo = _make_service()
        repo.create.return_value = _mock_user()

        service.create_user(UserCreateRequest(username="alice", password=SecretStr(PASSWORD)))

        username, password_hash = repo.create.call_args.args
        assert username == "alice"
        assert password_hash != PASSWORD
        assert verify_password(PASSWORD, password_hash)

    def test_password_is_masked_in_repr(self):
        dto = UserCreateRequest(username="alice", password=SecretStr(PASSWORD))

        assert PASSWORD not in repr(dto)
        assert PASSWORD not in str(dto)

    def test_repo_exception_propagates(self):
        service, repo = _make_service()
        repo.create.side_effect = RuntimeError("db failure")

        with pytest.raises(RuntimeError, match="db failure"):
            service.create_user(UserCreateRequest(username="alice", password=SecretStr(PASSWORD)))

    @pytest.mark.parametrize("username", ["abcd", "a" * 20, "user_name_1"])
    def test_accepts_valid_usernames(self, username):
        service, repo = _make_service()
        repo.create.return_value = _mock_user(username=username)

        result = service.create_user(UserCreateRequest(username=username, password=SecretStr(PASSWORD)))

        assert result.username == username

    @pytest.mark.parametrize("bad_username", ["ab", "a" * 21])
    def test_rejects_invalid_usernames_at_schema_level(self, bad_username):
        with pytest.raises(ValidationError):
            UserCreateRequest(username=bad_username, password=SecretStr(PASSWORD))

    @pytest.mark.parametrize("bad_password", ["", "short77", "a" * 129])
    def test_rejects_invalid_passwords_at_schema_level(self, bad_password):
        with pytest.raises(ValidationError):
            UserCreateRequest(username="alice", password=SecretStr(bad_password))

    @pytest.mark.parametrize("password", ["a" * 8, "a" * 128])
    def test_accepts_boundary_length_passwords(self, password):
        UserCreateRequest(username="alice", password=SecretStr(password))


# ---------------------------------------------------------------------------
# get_user()
# ---------------------------------------------------------------------------

class TestUserServiceGetUser:

    def test_returns_user_response_when_found(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_user(id=5, username="bob")

        result = service.get_user(5)

        assert isinstance(result, UserResponse)
        assert result.id == 5
        assert result.username == "bob"

    def test_calls_repo_get_by_id_with_correct_id(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_user()

        service.get_user(42)

        repo.get_by_id.assert_called_once_with(42)

    def test_repo_exception_propagates(self):
        service, repo = _make_service()
        repo.get_by_id.side_effect = RuntimeError("connection lost")

        with pytest.raises(RuntimeError, match="connection lost"):
            service.get_user(1)


# ---------------------------------------------------------------------------
# update_user()
# ---------------------------------------------------------------------------

class TestUserServiceUpdateUser:

    def test_returns_update_response_on_success(self):
        service, repo = _make_service()
        repo.update.return_value = _mock_user(id=3, username="charlie_v2")

        result = service.update_user(_mock_user(id=3), 3, UserUpdateRequest(username="charlie_v2"))

        assert isinstance(result, UserUpdateResponse)
        assert result.id == 3
        assert result.username == "charlie_v2"

    def test_response_contains_updated_at(self):
        service, repo = _make_service()
        repo.update.return_value = _mock_user()

        result = service.update_user(_mock_user(id=1), 1, UserUpdateRequest(username="newname"))

        assert result.updated_at == _NOW

    def test_calls_repo_update_with_correct_args(self):
        service, repo = _make_service()
        repo.update.return_value = _mock_user()
        dto = UserUpdateRequest(username="newname")

        service.update_user(_mock_user(id=7), 7, dto)

        repo.update.assert_called_once_with(7, dto)


# ---------------------------------------------------------------------------
# delete_user()
# ---------------------------------------------------------------------------

class TestUserServiceDeleteUser:

    def test_returns_true_when_deleted(self):
        service, repo = _make_service()
        repo.delete.return_value = True

        assert service.delete_user(_mock_user(id=1), 1) is True

    def test_returns_false_when_not_found(self):
        service, repo = _make_service()
        repo.delete.return_value = False

        assert service.delete_user(_mock_user(id=999), 999) is False

    def test_calls_repo_delete_with_correct_id(self):
        service, repo = _make_service()
        repo.delete.return_value = True

        service.delete_user(_mock_user(id=12), 12)

        repo.delete.assert_called_once_with(12)

    def test_repo_exception_propagates(self):
        service, repo = _make_service()
        repo.delete.side_effect = RuntimeError("disk full")

        with pytest.raises(RuntimeError, match="disk full"):
            service.delete_user(_mock_user(id=1), 1)

    def test_integrity_error_rolls_back_and_raises_owns_groups(self):
        service, repo = _make_service()
        repo.delete.side_effect = IntegrityError("DELETE", {}, Exception("foreign key violation"))

        with pytest.raises(UserOwnsGroupsError) as exc:
            service.delete_user(_mock_user(id=7), 7)

        assert exc.value.user_id == 7
        repo.db.rollback.assert_called_once()

    @pytest.mark.parametrize("user_id,expected", [(1, True), (2, False)])
    def test_parametrized_delete_results(self, user_id, expected):
        service, repo = _make_service()
        repo.delete.return_value = expected

        result = service.delete_user(_mock_user(id=user_id), user_id)

        assert result is expected


# ---------------------------------------------------------------------------
# Authorization: users may only modify their own account
# ---------------------------------------------------------------------------

class TestUserServiceAuthorization:

    def test_update_other_user_raises_permission_denied(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_user(id=7)

        with pytest.raises(PermissionDeniedError):
            service.update_user(_mock_user(id=42), 7, UserUpdateRequest(username="hacked"))

        repo.update.assert_not_called()

    def test_delete_other_user_raises_permission_denied(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_user(id=7)

        with pytest.raises(PermissionDeniedError):
            service.delete_user(_mock_user(id=42), 7)

        repo.delete.assert_not_called()

    @pytest.mark.parametrize("method", ["update", "delete"])
    def test_nonexistent_target_raises_not_found_before_permission_check(self, method):
        # Order matters: 404 (doesn't exist) is decided before 403 (not yours).
        service, repo = _make_service()
        repo.get_by_id.side_effect = NoResultFound()
        actor = _mock_user(id=42)

        with pytest.raises(UserNotFoundError):
            if method == "update":
                service.update_user(actor, 999, UserUpdateRequest(username="ghost"))
            else:
                service.delete_user(actor, 999)

        repo.update.assert_not_called()
        repo.delete.assert_not_called()

    def test_own_account_is_allowed(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_user(id=42)
        repo.delete.return_value = True

        assert service.delete_user(_mock_user(id=42), 42) is True
        repo.delete.assert_called_once_with(42)
