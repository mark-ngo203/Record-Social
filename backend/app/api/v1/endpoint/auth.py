from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, TokenClaims
from app.db.database import get_db
from app.exceptions.auth_exceptions import InvalidCredentialsError
from app.repositories.revoked_token_repository import RevokedTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth_dto import Token
from app.services.auth_service import AuthService

router = APIRouter()


@router.post("/login", status_code=200)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> Token:
    # OAuth2PasswordRequestForm reads `username` and `password` as form fields (OAuth 2.0 password grant).
    try:
        service = AuthService(UserRepository(db), RevokedTokenRepository(db))
        return service.login(form_data.username, form_data.password)
    except InvalidCredentialsError as e:
        # WWW-Authenticate tells the client which auth scheme to use (required alongside 401).
        raise HTTPException(status_code=401, detail=str(e), headers={"WWW-Authenticate": "Bearer"})


@router.post("/logout", status_code=204)
def logout(
    current_user: CurrentUser,  # rejects a token that is already logged out or whose user is gone
    claims: TokenClaims,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    AuthService(UserRepository(db), RevokedTokenRepository(db)).logout(claims)
