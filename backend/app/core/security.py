import datetime as dt

import jwt
from pwdlib import PasswordHash

from app.core.config import config

# Uses Argon2id with recommended settings. Each hash() call generates a fresh
# random salt and embeds algorithm, settings, and salt in the returned string.
password_hash = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a password for storage. Never store the plain password."""
    return password_hash.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Re-hash the typed password with the stored salt/settings and compare."""
    return password_hash.verify(plain_password, hashed_password)


# Verified against when a username doesn't exist, so that path costs the same
# Argon2 work as a wrong password and response time doesn't reveal which usernames exist.
DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing")


def create_access_token(user_id: int, expires_delta: dt.timedelta | None = None) -> str:
    """Build and sign a JWT identifying the user. Signed, not encrypted: keep claims minimal."""
    now = dt.datetime.now(dt.timezone.utc)
    expires_delta = expires_delta or dt.timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
    claims = {
        "sub": str(user_id),  # stable ID, never the username (usernames can change)
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(claims, config.JWT_SECRET_KEY, algorithm=config.JWT_ALGORITHM)
