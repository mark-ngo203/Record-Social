"""
Integration tests for /api/v1/auth, backed by the containerised PostgreSQL test DB.
"""
import jwt
import pytest

from app.core.config import config
from tests.auth_helpers import auth_headers

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/users/me"
USERS = "/api/v1/users"
PASSWORD = "correct-horse-battery"


@pytest.fixture
def registered_user(test_client) -> dict:
    resp = test_client.post(f"{USERS}/", json={"username": "alice", "password": PASSWORD})
    assert resp.status_code == 201
    return resp.json()


def _login(test_client, username: str, password: str):
    # Form fields, not JSON: OAuth 2.0 password grant format.
    return test_client.post(LOGIN, data={"username": username, "password": password})


class TestLogin:
    def test_returns_200_with_bearer_token(self, test_client, registered_user):
        resp = _login(test_client, "alice", PASSWORD)

        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "bearer"
        assert isinstance(body["access_token"], str)

    def test_token_sub_is_registered_user_id(self, test_client, registered_user):
        token = _login(test_client, "alice", PASSWORD).json()["access_token"]

        claims = jwt.decode(token, config.JWT_SECRET_KEY, algorithms=[config.JWT_ALGORITHM])
        assert claims["sub"] == str(registered_user["id"])

    def test_wrong_password_returns_401(self, test_client, registered_user):
        resp = _login(test_client, "alice", "wrong-password")

        assert resp.status_code == 401
        assert resp.headers["WWW-Authenticate"] == "Bearer"

    def test_unknown_username_returns_401(self, test_client):
        resp = _login(test_client, "ghost", PASSWORD)

        assert resp.status_code == 401
        assert resp.headers["WWW-Authenticate"] == "Bearer"

    def test_unknown_user_and_wrong_password_responses_are_identical(self, test_client, registered_user):
        unknown = _login(test_client, "ghost", PASSWORD)
        wrong = _login(test_client, "alice", "wrong-password")

        assert unknown.json() == wrong.json() == {"detail": "Invalid username or password"}

    def test_username_is_case_sensitive(self, test_client, registered_user):
        assert _login(test_client, "ALICE", PASSWORD).status_code == 401

    def test_json_body_is_rejected(self, test_client, registered_user):
        resp = test_client.post(LOGIN, json={"username": "alice", "password": PASSWORD})

        assert resp.status_code == 422

    def test_missing_fields_return_422(self, test_client):
        assert test_client.post(LOGIN, data={}).status_code == 422


def _login_headers(test_client) -> dict[str, str]:
    token = _login(test_client, "alice", PASSWORD).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class TestLogout:
    def test_token_stops_working_after_logout(self, test_client, registered_user):
        headers = _login_headers(test_client)
        assert test_client.get(ME, headers=headers).status_code == 200

        resp = test_client.post(LOGOUT, headers=headers)

        assert resp.status_code == 204
        assert resp.content == b""
        after = test_client.get(ME, headers=headers)
        assert after.status_code == 401
        assert after.headers["WWW-Authenticate"] == "Bearer"
        # Same body as any other bad token, so it doesn't reveal that the token was once valid.
        assert after.json() == {"detail": "Could not validate credentials"}

    def test_other_logins_of_the_same_user_keep_working(self, test_client, registered_user):
        phone, laptop = _login_headers(test_client), _login_headers(test_client)

        test_client.post(LOGOUT, headers=phone)

        assert test_client.get(ME, headers=laptop).status_code == 200

    def test_other_users_stay_logged_in(self, test_client, registered_user):
        bob = test_client.post(f"{USERS}/", json={"username": "bob", "password": PASSWORD}).json()
        bob_headers = auth_headers(bob["id"])

        test_client.post(LOGOUT, headers=_login_headers(test_client))

        assert test_client.get(ME, headers=bob_headers).status_code == 200

    def test_can_log_in_again_after_logout(self, test_client, registered_user):
        test_client.post(LOGOUT, headers=_login_headers(test_client))

        assert test_client.get(ME, headers=_login_headers(test_client)).status_code == 200

    def test_logging_out_twice_returns_401(self, test_client, registered_user):
        headers = _login_headers(test_client)
        test_client.post(LOGOUT, headers=headers)

        assert test_client.post(LOGOUT, headers=headers).status_code == 401

    def test_without_a_token_returns_401(self, test_client):
        assert test_client.post(LOGOUT).status_code == 401
