"""
Integration tests for get_current_user, exercised through GET /api/v1/users/me.

Every rejection must be the same 401 + WWW-Authenticate: Bearer response.
"""
import datetime as dt

import jwt
import pytest

from app.core.config import config
from app.core.security import create_access_token
from tests.auth_helpers import auth_headers

ME = "/api/v1/users/me"
USERS = "/api/v1/users"
LOGIN = "/api/v1/auth/login"
PASSWORD = "correct-horse-battery"
UNAUTHORIZED_BODY = {"detail": "Could not validate credentials"}


@pytest.fixture
def user(test_client) -> dict:
    resp = test_client.post(f"{USERS}/", json={"username": "alice", "password": PASSWORD})
    assert resp.status_code == 201
    return resp.json()


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _sign(claims: dict, key: str = config.JWT_SECRET_KEY, algorithm: str | None = None) -> str:
    return jwt.encode(claims, key, algorithm=algorithm or config.JWT_ALGORITHM)


def _claims(sub: str, **overrides) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    return {"sub": sub, "iat": now, "exp": now + dt.timedelta(minutes=5), "jti": "a" * 32, **overrides}


def _assert_rejected(resp, body: dict = UNAUTHORIZED_BODY):
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == "Bearer"
    assert resp.json() == body


class TestHappyPath:
    def test_register_login_then_me_returns_that_user(self, test_client, user):
        token = test_client.post(
            LOGIN, data={"username": "alice", "password": PASSWORD}
        ).json()["access_token"]

        resp = test_client.get(ME, headers=_bearer(token))

        assert resp.status_code == 200
        assert resp.json()["id"] == user["id"]
        assert resp.json()["username"] == "alice"

    def test_me_never_exposes_password_hash(self, test_client, user):
        resp = test_client.get(ME, headers=_bearer(create_access_token(user["id"])))

        assert "password_hash" not in resp.json()

    def test_me_still_works_after_username_change(self, test_client, user):
        token = create_access_token(user["id"])
        test_client.put(f"{USERS}/{user['id']}", headers=auth_headers(user['id']), json={"username": "alice_v2"})

        resp = test_client.get(ME, headers=_bearer(token))

        assert resp.status_code == 200
        assert resp.json()["username"] == "alice_v2"


class TestRejections:
    def test_missing_authorization_header(self, test_client):
        # Rejected by OAuth2PasswordBearer before get_current_user runs.
        _assert_rejected(test_client.get(ME), body={"detail": "Not authenticated"})

    def test_non_bearer_scheme(self, test_client, user):
        resp = test_client.get(
            ME, headers={"Authorization": f"Basic {create_access_token(user['id'])}"}
        )
        _assert_rejected(resp, body={"detail": "Not authenticated"})

    def test_garbage_token(self, test_client):
        _assert_rejected(test_client.get(ME, headers=_bearer("not-a-jwt")))

    def test_signed_with_wrong_secret(self, test_client, user):
        token = _sign(_claims(str(user["id"])), key="attacker-secret-that-is-at-least-32-bytes")
        _assert_rejected(test_client.get(ME, headers=_bearer(token)))

    def test_tampered_payload(self, test_client, user):
        header, _, signature = create_access_token(user["id"]).split(".")
        forged_payload = create_access_token(user["id"] + 1).split(".")[1]

        resp = test_client.get(ME, headers=_bearer(f"{header}.{forged_payload}.{signature}"))

        _assert_rejected(resp)

    def test_alg_none_token(self, test_client, user):
        token = jwt.encode(_claims(str(user["id"])), None, algorithm="none")
        _assert_rejected(test_client.get(ME, headers=_bearer(token)))

    def test_expired_token(self, test_client, user):
        token = create_access_token(user["id"], expires_delta=dt.timedelta(seconds=-1))
        _assert_rejected(test_client.get(ME, headers=_bearer(token)))

    @pytest.mark.parametrize("missing", ["sub", "exp", "iat", "jti"])
    def test_missing_required_claim(self, test_client, user, missing):
        claims = _claims(str(user["id"]))
        del claims[missing]
        _assert_rejected(test_client.get(ME, headers=_bearer(_sign(claims))))

    @pytest.mark.parametrize("bad_sub", ["alice", "", "1.5"])
    def test_non_numeric_sub(self, test_client, bad_sub):
        _assert_rejected(test_client.get(ME, headers=_bearer(_sign(_claims(bad_sub)))))

    def test_user_deleted_after_token_issued(self, test_client, user):
        token = create_access_token(user["id"])
        assert test_client.delete(f"{USERS}/{user['id']}", headers=auth_headers(user['id'])).status_code == 204

        _assert_rejected(test_client.get(ME, headers=_bearer(token)))

    def test_valid_token_for_nonexistent_user(self, test_client):
        _assert_rejected(test_client.get(ME, headers=_bearer(create_access_token(999999))))
