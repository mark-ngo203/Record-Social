"""
Integration tests for /api/v1/auth, backed by the containerised PostgreSQL test DB.
"""
import jwt
import pytest

from app.core.config import config

LOGIN = "/api/v1/auth/login"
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
