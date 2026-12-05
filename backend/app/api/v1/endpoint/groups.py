from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.database import get_db
from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.group_exceptions import (
    AlreadyGroupMemberError,
    DuplicateGroupNameException,
    GroupFullError,
    GroupNotFoundError,
    NotGroupMemberError,
)
from app.repositories.group_repository import GroupRepository
from app.schemas.group_dto import (
    GroupCreateRequest,
    GroupCreateResponse,
    GroupMembershipResponse,
    GroupResponse,
)
from app.services.group_service import GroupService

router = APIRouter()

DbSession = Annotated[Session, Depends(get_db)]


@router.post("/", status_code=201)
def create_group(group: GroupCreateRequest, current_user: CurrentUser, db: DbSession) -> GroupCreateResponse:
    try:
        service = GroupService(GroupRepository(db))
        return service.create_group(current_user, group)
    except DuplicateGroupNameException as e:
        raise HTTPException(status_code=409, detail=str(e))


# Declared before /{group_id} so "me" isn't matched as a group id.
@router.get("/me", status_code=200)
def list_my_groups(current_user: CurrentUser, db: DbSession) -> list[GroupResponse]:
    service = GroupService(GroupRepository(db))
    return service.list_my_groups(current_user)


# Public on purpose (listed in PUBLIC_ROUTES in tests/integration/routers/test_auth_guard.py).
@router.get("/{group_id}", status_code=200)
def get_group(group_id: int, db: DbSession) -> GroupResponse:
    try:
        service = GroupService(GroupRepository(db))
        return service.get_group(group_id)
    except GroupNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: int, current_user: CurrentUser, db: DbSession) -> None:
    try:
        service = GroupService(GroupRepository(db))
        service.delete_group(current_user, group_id)
    except GroupNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/{group_id}/members", status_code=201)
def join_group(group_id: int, current_user: CurrentUser, db: DbSession) -> GroupMembershipResponse:
    try:
        service = GroupService(GroupRepository(db))
        return service.join_group(current_user, group_id)
    except GroupNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except (AlreadyGroupMemberError, GroupFullError) as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{group_id}/members/me", status_code=204)
def leave_group(group_id: int, current_user: CurrentUser, db: DbSession) -> None:
    try:
        service = GroupService(GroupRepository(db))
        service.leave_group(current_user, group_id)
    except (GroupNotFoundError, NotGroupMemberError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))
