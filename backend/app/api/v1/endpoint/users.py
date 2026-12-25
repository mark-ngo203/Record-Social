from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import CurrentUser
from app.db.database import get_db
from app.exceptions.auth_exceptions import PermissionDeniedError
from app.exceptions.user_exceptions import (
    DuplicateUsernameException,
    UserNotFoundError,
    UserOwnsGroupsError,
)
from app.repositories.user_repository import UserRepository
from app.schemas.user_dto import (
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
    UserUpdateResponse,
)
from app.services.user_service import UserService

router = APIRouter()

@router.post("/", status_code=201)
def create_user(user: UserCreateRequest, db=Depends(get_db)) -> UserResponse:
    try:
        service = UserService(UserRepository(db))
        created_user = service.create_user(user)

        return created_user
    except DuplicateUsernameException as e:
        raise HTTPException(status_code=409, detail=str(e))

# Must be declared before "/{user_id}", or "me" would be matched as a user_id (and fail int parsing).
@router.get("/me", status_code=200)
def read_current_user(current_user: CurrentUser) -> UserResponse:
    """Identity comes from the verified token, never from a client-supplied ID."""
    return UserResponse.model_validate(current_user)

@router.get("/{user_id}", status_code=200)
def get_user(user_id: int, db=Depends(get_db)) -> UserResponse:
    try:
        service = UserService(UserRepository(db))
        user = service.get_user(user_id)

        return user
    except UserNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.put("/{user_id}", status_code=200)
def update_user(user_id: int, user: UserUpdateRequest, current_user: CurrentUser, db=Depends(get_db)) -> UserUpdateResponse:
    try:
        service = UserService(UserRepository(db))
        updated_user = service.update_user(current_user, user_id, user)

        return updated_user
    except UserNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except DuplicateUsernameException as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, current_user: CurrentUser, db=Depends(get_db)) -> None:
    try:
        service = UserService(UserRepository(db))
        service.delete_user(current_user, user_id)

        return
    except UserNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionDeniedError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except UserOwnsGroupsError as e:
        raise HTTPException(status_code=409, detail=str(e))
