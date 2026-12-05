"""
Unit tests for GroupService.

The repository layer is replaced with a MagicMock so these tests verify
only the orchestration, response-DTO mapping, and error-handling logic
that lives inside GroupService itself — no database is involved.
"""
import datetime as dt
import logging
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.group_exceptions import (
    AlreadyGroupMemberError,
    GroupFullError,
    GroupNotFoundError,
    NotGroupMemberError,
)
from app.schemas.group_dto import (
    GroupCreateRequest,
    GroupCreateResponse,
    GroupMembershipResponse,
    GroupResponse,
)
from app.services.group_service import GroupService

_NOW = dt.datetime(2024, 1, 15, 12, 0, 0, tzinfo=dt.timezone.utc)


def _mock_group(id: int = 1, name: str = "testgroup", owner_id: int = 10) -> MagicMock:
    group = MagicMock()
    group.id = id
    group.name = name
    group.owner_id = owner_id
    group.max_members = 5
    group.album_event_duration = "weekly"
    group.created_at = _NOW
    return group


OWNER_ID = 10


def _user(id: int) -> MagicMock:
    user = MagicMock()
    user.id = id
    user.username = f"user{id}"
    return user


def _owner() -> MagicMock:
    return _user(OWNER_ID)


def _make_service(repo: MagicMock | None = None) -> tuple[GroupService, MagicMock]:
    repo = repo or MagicMock()
    # By default the group exists and is owned by OWNER_ID, so the ownership check passes.
    repo.get_by_id.return_value = _mock_group(owner_id=OWNER_ID)
    return GroupService(repo), repo


class TestGroupServiceGetGroup:

    def test_returns_group_response_when_found(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_group(id=5, name="bookclub", owner_id=7)

        result = service.get_group(5)

        assert isinstance(result, GroupResponse)
        assert result.id == 5
        assert result.name == "bookclub"
        assert result.owner_id == 7
        assert result.created_at == _NOW

    def test_calls_repo_get_by_id_with_correct_id(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_group()

        service.get_group(42)

        repo.get_by_id.assert_called_once_with(42)

    def test_raises_group_not_found_when_missing(self):
        service, repo = _make_service()
        repo.get_by_id.side_effect = NoResultFound()

        with pytest.raises(GroupNotFoundError) as exc:
            service.get_group(999)

        assert exc.value.group_id == 999

    def test_logs_warning_when_missing(self, caplog):
        service, repo = _make_service()
        repo.get_by_id.side_effect = NoResultFound()

        with caplog.at_level(logging.WARNING, logger="group_service"), pytest.raises(GroupNotFoundError):
            service.get_group(999)

        assert "Group not found" in caplog.text

    def test_logs_info_when_found(self, caplog):
        service, repo = _make_service()
        repo.get_by_id.return_value = _mock_group()

        with caplog.at_level(logging.INFO, logger="group_service"):
            service.get_group(1)

        assert "Retrieved group" in caplog.text

    def test_repo_exception_propagates(self):
        service, repo = _make_service()
        repo.get_by_id.side_effect = RuntimeError("connection lost")

        with pytest.raises(RuntimeError, match="connection lost"):
            service.get_group(1)


class TestGroupServiceDeleteGroup:

    def test_returns_true_when_deleted(self):
        service, repo = _make_service()
        repo.delete.return_value = True

        assert service.delete_group(_owner(), 1) is True

    def test_calls_repo_delete_with_correct_id(self):
        service, repo = _make_service()
        repo.delete.return_value = True

        service.delete_group(_owner(), 12)

        repo.delete.assert_called_once_with(12)

    def test_raises_group_not_found_when_missing(self):
        service, repo = _make_service()
        repo.delete.side_effect = NoResultFound()

        with pytest.raises(GroupNotFoundError) as exc:
            service.delete_group(_owner(), 999)

        assert exc.value.group_id == 999

    def test_logs_warning_when_missing(self, caplog):
        service, repo = _make_service()
        repo.delete.side_effect = NoResultFound()

        with caplog.at_level(logging.WARNING, logger="group_service"), pytest.raises(GroupNotFoundError):
            service.delete_group(_owner(), 999)

        assert "Group not found for deletion" in caplog.text

    def test_logs_info_when_deleted(self, caplog):
        service, repo = _make_service()
        repo.delete.return_value = True

        with caplog.at_level(logging.INFO, logger="group_service"):
            service.delete_group(_owner(), 1)

        assert "Deleted group" in caplog.text

    def test_repo_exception_propagates(self):
        service, repo = _make_service()
        repo.delete.side_effect = RuntimeError("disk full")

        with pytest.raises(RuntimeError, match="disk full"):
            service.delete_group(_owner(), 1)


class TestGroupServiceCreateGroup:

    def test_owner_is_the_acting_user(self):
        service, repo = _make_service()
        repo.create.return_value = _mock_group(owner_id=42)
        dto = GroupCreateRequest(name="jazz club", max_members=5, album_event_duration="weekly")

        result = service.create_group(_user(42), dto)

        repo.create.assert_called_once_with(42, "user42", dto)
        assert isinstance(result, GroupCreateResponse)
        assert result.owner_id == 42

    def test_request_cannot_set_owner(self):
        # Mass assignment: an undeclared owner_id in the body is dropped by Pydantic.
        dto = GroupCreateRequest.model_validate(
            {"name": "jazz club", "max_members": 5, "album_event_duration": "weekly", "owner_id": 7}
        )

        assert "owner_id" not in dto.model_dump()


class TestGroupServiceDeleteAuthorization:

    def test_non_owner_raises_permission_denied(self):
        service, repo = _make_service()

        with pytest.raises(PermissionDeniedError):
            service.delete_group(_user(42), 1)

        repo.delete.assert_not_called()

    def test_missing_group_raises_not_found_before_permission_check(self):
        service, repo = _make_service()
        repo.get_by_id.side_effect = NoResultFound()

        with pytest.raises(GroupNotFoundError):
            service.delete_group(_user(42), 999)

        repo.delete.assert_not_called()

    def test_owner_is_allowed(self):
        service, repo = _make_service()
        repo.delete.return_value = True

        assert service.delete_group(_owner(), 1) is True
        repo.get_by_id.assert_called_once_with(1)
        repo.delete.assert_called_once_with(1)

    def test_logs_permission_denied(self, caplog):
        service, _ = _make_service()

        with caplog.at_level(logging.WARNING, logger="group_service"), pytest.raises(PermissionDeniedError):
            service.delete_group(_user(42), 1)

        assert "Permission denied" in caplog.text


MEMBER_ID = 42


def _mock_membership(group_id: int = 1, user_id: int = MEMBER_ID, role: str = "member") -> MagicMock:
    membership = MagicMock()
    membership.group_id = group_id
    membership.user_id = user_id
    membership.name = f"user{user_id}"
    membership.role = role
    return membership


def _make_join_service(max_members: int = 5, member_count: int = 0, already_member: bool = False) -> tuple[GroupService, MagicMock]:
    service, repo = _make_service()
    group = _mock_group(owner_id=OWNER_ID)
    group.max_members = max_members
    repo.get_by_id_for_update.return_value = group
    repo.is_member.return_value = already_member
    repo.count_members.return_value = member_count
    repo.add_member.side_effect = lambda group_id, user_id, name, role: _mock_membership(group_id, user_id, role)
    return service, repo


class TestGroupServiceJoinGroup:

    def test_adds_acting_user_as_member(self):
        service, repo = _make_join_service()

        result = service.join_group(_user(MEMBER_ID), 1)

        repo.add_member.assert_called_once_with(1, MEMBER_ID, f"user{MEMBER_ID}", "member")
        assert isinstance(result, GroupMembershipResponse)
        assert result.user_id == MEMBER_ID
        assert result.group_id == 1
        assert result.role == "member"

    def test_locks_group_row_before_checking_capacity(self):
        service, repo = _make_join_service()

        service.join_group(_user(MEMBER_ID), 7)

        repo.get_by_id_for_update.assert_called_once_with(7)
        repo.get_by_id.assert_not_called()

    def test_missing_group_raises_not_found(self):
        service, repo = _make_join_service()
        repo.get_by_id_for_update.side_effect = NoResultFound()

        with pytest.raises(GroupNotFoundError) as exc:
            service.join_group(_user(MEMBER_ID), 999)

        assert exc.value.group_id == 999
        repo.add_member.assert_not_called()

    def test_existing_member_raises_already_member(self):
        service, repo = _make_join_service(already_member=True)

        with pytest.raises(AlreadyGroupMemberError):
            service.join_group(_user(MEMBER_ID), 1)

        repo.add_member.assert_not_called()
        repo.db.rollback.assert_called_once()

    def test_full_group_raises_group_full(self):
        service, repo = _make_join_service(max_members=3, member_count=3)

        with pytest.raises(GroupFullError) as exc:
            service.join_group(_user(MEMBER_ID), 1)

        assert exc.value.group_id == 1
        repo.add_member.assert_not_called()
        repo.db.rollback.assert_called_once()

    def test_last_free_slot_can_be_taken(self):
        service, repo = _make_join_service(max_members=3, member_count=2)

        service.join_group(_user(MEMBER_ID), 1)

        repo.add_member.assert_called_once()

    def test_integrity_error_rolls_back_and_raises_already_member(self):
        service, repo = _make_join_service()
        repo.add_member.side_effect = IntegrityError("INSERT", {}, Exception("duplicate key"))

        with pytest.raises(AlreadyGroupMemberError):
            service.join_group(_user(MEMBER_ID), 1)

        repo.db.rollback.assert_called_once()

    def test_logs_info_when_joined(self, caplog):
        service, _ = _make_join_service()

        with caplog.at_level(logging.INFO, logger="group_service"):
            service.join_group(_user(MEMBER_ID), 1)

        assert "User joined group" in caplog.text


class TestGroupServiceLeaveGroup:

    def test_removes_acting_user(self):
        service, repo = _make_service()

        assert service.leave_group(_user(MEMBER_ID), 3) is None

        repo.remove_member.assert_called_once_with(3, MEMBER_ID)

    def test_missing_group_raises_not_found(self):
        service, repo = _make_service()
        repo.get_by_id.side_effect = NoResultFound()

        with pytest.raises(GroupNotFoundError) as exc:
            service.leave_group(_user(MEMBER_ID), 999)

        assert exc.value.group_id == 999
        repo.remove_member.assert_not_called()

    def test_owner_cannot_leave(self):
        service, repo = _make_service()

        with pytest.raises(PermissionDeniedError, match="owner cannot leave"):
            service.leave_group(_owner(), 1)

        repo.remove_member.assert_not_called()

    def test_non_member_raises_not_group_member(self):
        service, repo = _make_service()
        repo.remove_member.side_effect = NoResultFound()

        with pytest.raises(NotGroupMemberError) as exc:
            service.leave_group(_user(MEMBER_ID), 1)

        assert exc.value.group_id == 1

    def test_logs_info_when_left(self, caplog):
        service, _ = _make_service()

        with caplog.at_level(logging.INFO, logger="group_service"):
            service.leave_group(_user(MEMBER_ID), 1)

        assert "User left group" in caplog.text


class TestGroupServiceListMyGroups:

    def test_returns_group_responses_for_actor(self):
        service, repo = _make_service()
        repo.list_for_member.return_value = [_mock_group(id=1, name="first"), _mock_group(id=2, name="second")]

        result = service.list_my_groups(_user(42))

        repo.list_for_member.assert_called_once_with(42)
        assert all(isinstance(g, GroupResponse) for g in result)
        assert [g.name for g in result] == ["first", "second"]

    def test_returns_empty_list_when_no_memberships(self):
        service, repo = _make_service()
        repo.list_for_member.return_value = []

        assert service.list_my_groups(_user(42)) == []

    def test_logs_info(self, caplog):
        service, repo = _make_service()
        repo.list_for_member.return_value = []

        with caplog.at_level(logging.INFO, logger="group_service"):
            service.list_my_groups(_user(42))

        assert "Listed groups for member" in caplog.text
