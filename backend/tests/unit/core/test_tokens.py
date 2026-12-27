import datetime as dt

import jwt
import pytest

from app.core.config import config
from app.core.security import create_access_token, decode_access_token


def _decode(token: str, key: str = config.JWT_SECRET_KEY) -> dict:
    return jwt.decode(token, key, algorithms=[config.JWT_ALGORITHM])


class TestCreateAccessToken:
    def test_sub_is_user_id_as_string(self):
        assert _decode(create_access_token(42))["sub"] == "42"

    def test_has_iat_and_exp(self):
        claims = _decode(create_access_token(42))

        assert "iat" in claims
        assert "exp" in claims

    def test_default_expiry_matches_config(self):
        claims = _decode(create_access_token(42))

        assert claims["exp"] - claims["iat"] == config.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    def test_custom_expiry(self):
        claims = _decode(create_access_token(42, expires_delta=dt.timedelta(minutes=5)))

        assert claims["exp"] - claims["iat"] == 5 * 60

    def test_contains_only_minimal_claims(self):
        assert set(_decode(create_access_token(42))) == {"sub", "iat", "exp", "jti"}

    def test_each_token_has_its_own_jti(self):
        # Same user, same second: still two separate logins.
        assert _decode(create_access_token(42))["jti"] != _decode(create_access_token(42))["jti"]

    def test_rejected_when_verified_with_wrong_secret(self):
        with pytest.raises(jwt.InvalidSignatureError):
            _decode(create_access_token(42), key="a-different-secret-that-is-at-least-32-bytes")

    def test_tampered_payload_is_rejected(self):
        header, _, signature = create_access_token(42).split(".")
        forged_payload = create_access_token(1).split(".")[1]

        with pytest.raises(jwt.InvalidSignatureError):
            _decode(f"{header}.{forged_payload}.{signature}")

    def test_expired_token_is_rejected(self):
        token = create_access_token(42, expires_delta=dt.timedelta(seconds=-1))

        with pytest.raises(jwt.ExpiredSignatureError):
            _decode(token)


class TestDecodeAccessToken:
    def test_returns_the_claims_of_the_token(self):
        token = create_access_token(42)
        raw = _decode(token)

        claims = decode_access_token(token)

        assert claims.user_id == 42
        assert claims.jti == raw["jti"]
        assert claims.expires_at == dt.datetime.fromtimestamp(raw["exp"], tz=dt.timezone.utc)
