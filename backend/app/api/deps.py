"""Shared FastAPI dependencies for API endpoints."""
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from app.core.security import AccessTokenClaims, decode_access_token
from app.db.database import get_db
from app.models.user import User
from app.repositories.revoked_token_repository import RevokedTokenRepository
from app.repositories.user_repository import UserRepository

# Reads "Authorization: Bearer <token>" and responds 401 by itself if the header is missing.
# tokenUrl tells the /docs "Authorize" button where to log in.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def _credentials_exception() -> HTTPException:
    # One generic response for every failure, so attackers can't tell which check they tripped.
    return HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_token_claims(token: Annotated[str, Depends(oauth2_scheme)]) -> AccessTokenClaims:
    """Verify the JWT itself. Not enough to authenticate a request: use CurrentUser for that."""
    try:
        return decode_access_token(token)  # signature, exp, algorithm, claims
    except jwt.InvalidTokenError:
        raise _credentials_exception() from None


# Shorthand for endpoints that need the token as well as the user, such as logout
TokenClaims = Annotated[AccessTokenClaims, Depends(get_token_claims)]


def get_current_user(
    claims: TokenClaims,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Authenticate the request: verify the JWT, check it wasn't logged out, then load the user it names."""
    if RevokedTokenRepository(db).exists(claims.jti):
        raise _credentials_exception()

    try:
        # The token can outlive the account, so confirm the user still exists.
        return UserRepository(db).get_by_id(claims.user_id)
    except NoResultFound:
        raise _credentials_exception() from None


# Shorthand for endpoints: `current_user: CurrentUser`
CurrentUser = Annotated[User, Depends(get_current_user)]
