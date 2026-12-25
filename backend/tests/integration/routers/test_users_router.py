"""
Integration tests for the /api/v1/users router.

Uses FastAPI's TestClient backed by a real (containerised) PostgreSQL
database through the `test_client` fixture in conftest.py. Each test
is isolated via a rolled-back transaction.

These tests document the current API behavior:
  - GET /{user_id} returns HTTP 200 on success.
  - POST /{user_id} (update) with a non-existent user returns HTTP 404.
"""
import pytest

from app.core.security import verify_password
from app.models.user import User
from tests.auth_helpers import auth_headers
from tests.factories import make_user

BASE = "/api/v1/users"
PASSWORD = "correct-horse-battery"


# ---------------------------------------------------------------------------
# POST /api/v1/users/  — create
# ---------------------------------------------------------------------------

class TestCreateUser:

    def test_returns_201_on_success(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"})
        assert resp.status_code == 201

    def test_response_body_contains_id(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"})
        data = resp.json()
        assert "id" in data
        assert isinstance(data["id"], int)

    def test_response_body_contains_username(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"})
        assert resp.json()["username"] == "alice"

    def test_response_body_contains_created_at(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"})
        assert "created_at" in resp.json()

    def test_username_too_short_returns_422(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "ab"})
        assert resp.status_code == 422

    def test_username_too_long_returns_422(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "a" * 21})
        assert resp.status_code == 422

    def test_empty_username_returns_422(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": ""})
        assert resp.status_code == 422

    def test_missing_username_field_returns_422(self, test_client):
        resp = test_client.post(f"{BASE}/", json={})
        assert resp.status_code == 422

    def test_missing_password_returns_422(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"username": "alice"})
        assert resp.status_code == 422

    @pytest.mark.parametrize("bad_password", ["", "short77", "a" * 129])
    def test_invalid_password_length_returns_422(self, test_client, bad_password):
        resp = test_client.post(
            f"{BASE}/", json={"username": "alice", "password": bad_password}
        )
        assert resp.status_code == 422

    def test_response_never_contains_password_or_hash(self, test_client):
        resp = test_client.post(
            f"{BASE}/", json={"username": "alice", "password": PASSWORD}
        )
        body = resp.json()
        assert "password" not in body
        assert "password_hash" not in body
        assert PASSWORD not in resp.text

    def test_stores_argon2_hash_not_plain_password(self, test_client, db_session):
        resp = test_client.post(
            f"{BASE}/", json={"username": "alice", "password": PASSWORD}
        )
        user = db_session.get(User, resp.json()["id"])
        assert user.password_hash != PASSWORD
        assert user.password_hash.startswith("$argon2id$")
        assert verify_password(PASSWORD, user.password_hash)

    def test_minimum_length_username_accepted(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "abcd"})
        assert resp.status_code == 201

    def test_maximum_length_username_accepted(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "a" * 20})
        assert resp.status_code == 201

    def test_duplicate_username_raises_error(self, test_client):
        test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "dupuser"})
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "dupuser"})
        assert resp.status_code == 409

    @pytest.mark.parametrize("username", [
        "alice",
        "user_123",
        "TestUser01",
        "abcd",
        "a" * 20,
    ])
    def test_valid_usernames_return_201(self, test_client, username):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": username})
        assert resp.status_code == 201


# ---------------------------------------------------------------------------
# GET /api/v1/users/{user_id}  — retrieve
# ---------------------------------------------------------------------------

class TestGetUser:

    def test_returns_200_for_existing_user(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "bob"}).json()
        resp = test_client.get(f"{BASE}/{created['id']}")
        assert resp.status_code == 200

    def test_response_body_matches_created_user(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "bob"}).json()
        resp = test_client.get(f"{BASE}/{created['id']}")
        data = resp.json()
        assert data["id"] == created["id"]
        assert data["username"] == "bob"

    def test_returns_404_for_nonexistent_user(self, test_client):
        resp = test_client.get(f"{BASE}/999999")
        assert resp.status_code == 404

    def test_404_response_has_detail_field(self, test_client):
        resp = test_client.get(f"{BASE}/999999")
        assert "detail" in resp.json()

    def test_response_contains_created_at(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "carol"}).json()
        resp = test_client.get(f"{BASE}/{created['id']}")
        assert "created_at" in resp.json()

    def test_response_does_not_expose_password_hash(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "carol"}).json()
        resp = test_client.get(f"{BASE}/{created['id']}")
        assert "password_hash" not in resp.json()

    @pytest.mark.parametrize("bad_id", [0, -1])
    def test_invalid_ids_return_404(self, test_client, bad_id):
        resp = test_client.get(f"{BASE}/{bad_id}")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/v1/users/{user_id}  — update
# ---------------------------------------------------------------------------

class TestUpdateUser:

    def test_returns_200_on_success(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "dave"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "daveupdated"}
        )
        assert resp.status_code == 200

    def test_response_reflects_new_username(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "eve"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "eveupdated"}
        )
        assert resp.json()["username"] == "eveupdated"

    def test_response_preserves_id(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "frank"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "frankupdated"}
        )
        assert resp.json()["id"] == created["id"]

    def test_response_contains_updated_at(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "grace"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "graceupdated"}
        )
        assert "updated_at" in resp.json()

    def test_new_username_too_short_returns_422(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "henry"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "hi"}
        )
        assert resp.status_code == 422

    def test_new_username_too_long_returns_422(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "ivan"}).json()
        resp = test_client.put(
            f"{BASE}/{created['id']}", headers=auth_headers(created['id']), json={"username": "a" * 21}
        )
        assert resp.status_code == 422

    def test_nonexistent_user_returns_404(self, test_client):
        # Authenticated caller, but the target doesn't exist: 404 is checked before 403.
        me = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "searcher"}).json()
        resp = test_client.put(
            f"{BASE}/999999", headers=auth_headers(me["id"]), json={"username": "ghost"}
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/v1/users/{user_id}  — delete
# ---------------------------------------------------------------------------

def _create_group(test_client, headers: dict[str, str]) -> dict:
    payload = {"name": "jazz club", "max_members": 5, "album_event_duration": "weekly"}
    return test_client.post("/api/v1/groups/", json=payload, headers=headers).json()


class TestDeleteUser:

    def test_returns_204_on_success(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "julia"}).json()
        resp = test_client.delete(f"{BASE}/{created['id']}", headers=auth_headers(created['id']))
        assert resp.status_code == 204

    def test_204_response_has_no_body(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "karen"}).json()
        resp = test_client.delete(f"{BASE}/{created['id']}", headers=auth_headers(created['id']))
        assert resp.content == b""

    def test_returns_404_for_nonexistent_user(self, test_client):
        me = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "searcher"}).json()
        resp = test_client.delete(f"{BASE}/999999", headers=auth_headers(me["id"]))
        assert resp.status_code == 404

    def test_subsequent_get_returns_404(self, test_client):
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "leo"}).json()
        test_client.delete(f"{BASE}/{created['id']}", headers=auth_headers(created['id']))

        resp = test_client.get(f"{BASE}/{created['id']}")
        assert resp.status_code == 404

    def test_double_delete_returns_401(self, test_client):
        # After deleting their account, the user's token no longer maps to a user,
        # so get_current_user rejects it before the delete logic runs.
        created = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "mia"}).json()
        test_client.delete(f"{BASE}/{created['id']}", headers=auth_headers(created['id']))
        resp = test_client.delete(f"{BASE}/{created['id']}", headers=auth_headers(created['id']))
        assert resp.status_code == 401

    def test_group_owner_gets_409_and_nothing_is_deleted(self, test_client):
        alice = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"}).json()
        headers = auth_headers(alice["id"])
        group = _create_group(test_client, headers)

        resp = test_client.delete(f"{BASE}/{alice['id']}", headers=headers)

        assert resp.status_code == 409
        assert resp.json() == {"detail": "Delete the groups you own before deleting your account"}
        assert test_client.get(f"{BASE}/{alice['id']}").status_code == 200
        assert [g["id"] for g in test_client.get("/api/v1/groups/me", headers=headers).json()] == [group["id"]]

    def test_owner_can_delete_account_after_deleting_groups(self, test_client):
        alice = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"}).json()
        headers = auth_headers(alice["id"])
        group = _create_group(test_client, headers)

        assert test_client.delete(f"/api/v1/groups/{group['id']}", headers=headers).status_code == 204
        assert test_client.delete(f"{BASE}/{alice['id']}", headers=headers).status_code == 204

    def test_member_can_delete_account_without_affecting_group(self, test_client):
        alice, bob = (
            test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": name}).json()
            for name in ("alice", "bob")
        )
        group = _create_group(test_client, auth_headers(alice["id"]))
        test_client.post(f"/api/v1/groups/{group['id']}/members", headers=auth_headers(bob["id"]))

        assert test_client.delete(f"{BASE}/{bob['id']}", headers=auth_headers(bob["id"])).status_code == 204
        assert test_client.get(f"/api/v1/groups/{group['id']}").status_code == 200


# ---------------------------------------------------------------------------
# Authorization: users may only modify their own account
# ---------------------------------------------------------------------------

class TestUserAuthorization:

    @pytest.fixture
    def alice_and_bob(self, test_client) -> tuple[dict, dict]:
        alice = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "alice"}).json()
        bob = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "bob"}).json()
        return alice, bob

    # --- 401: not authenticated ---

    def test_update_without_token_returns_401(self, test_client, alice_and_bob):
        alice, _ = alice_and_bob
        resp = test_client.put(f"{BASE}/{alice['id']}", json={"username": "hacked"})
        assert resp.status_code == 401

    def test_delete_without_token_returns_401(self, test_client, alice_and_bob):
        alice, _ = alice_and_bob
        resp = test_client.delete(f"{BASE}/{alice['id']}")
        assert resp.status_code == 401

    # --- 403: authenticated, but not your account (IDOR / BOLA) ---

    def test_update_other_user_returns_403(self, test_client, alice_and_bob):
        alice, bob = alice_and_bob
        resp = test_client.put(
            f"{BASE}/{alice['id']}", headers=auth_headers(bob["id"]), json={"username": "hacked"}
        )
        assert resp.status_code == 403
        assert resp.json() == {"detail": "You can only modify your own account"}

    def test_update_other_user_does_not_change_them(self, test_client, alice_and_bob):
        alice, bob = alice_and_bob
        test_client.put(
            f"{BASE}/{alice['id']}", headers=auth_headers(bob["id"]), json={"username": "hacked"}
        )
        assert test_client.get(f"{BASE}/{alice['id']}").json()["username"] == "alice"

    def test_delete_other_user_returns_403(self, test_client, alice_and_bob):
        alice, bob = alice_and_bob
        resp = test_client.delete(f"{BASE}/{alice['id']}", headers=auth_headers(bob["id"]))
        assert resp.status_code == 403

    def test_delete_other_user_does_not_delete_them(self, test_client, alice_and_bob):
        alice, bob = alice_and_bob
        test_client.delete(f"{BASE}/{alice['id']}", headers=auth_headers(bob["id"]))
        assert test_client.get(f"{BASE}/{alice['id']}").status_code == 200

    # --- Check order: 401 before 404, 404 before 403 ---

    def test_nonexistent_user_without_token_returns_401_not_404(self, test_client):
        assert test_client.delete(f"{BASE}/999999").status_code == 401

    def test_public_endpoints_need_no_token(self, test_client, alice_and_bob):
        alice, _ = alice_and_bob
        assert test_client.get(f"{BASE}/{alice['id']}").status_code == 200


# ---------------------------------------------------------------------------
# Error response shape validation
# ---------------------------------------------------------------------------

class TestErrorResponseShape:

    def test_404_detail_is_string(self, test_client):
        resp = test_client.get(f"{BASE}/999999")
        detail = resp.json().get("detail")
        assert isinstance(detail, str)

    def test_422_detail_is_list(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "x"})
        detail = resp.json().get("detail")
        assert isinstance(detail, list)

    def test_422_detail_contains_loc_and_msg(self, test_client):
        resp = test_client.post(f"{BASE}/", json={"password": PASSWORD, "username": "x"})
        first_error = resp.json()["detail"][0]
        assert "loc" in first_error
        assert "msg" in first_error


# ---------------------------------------------------------------------------
# Same authorization rules, written with the `login_as` override.
#
# Compare with TestUserAuthorization above: no tokens or headers, so each test
# reads as just the business rule. Token handling is covered once, with real
# tokens, in test_current_user.py and test_auth_guard.py.
# ---------------------------------------------------------------------------

class TestUserAuthorizationWithOverride:

    def test_owner_can_update_self(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        login_as(alice)

        resp = test_client.put(f"{BASE}/{alice.id}", json={"username": "alice_v2"})

        assert resp.status_code == 200
        assert resp.json()["username"] == "alice_v2"

    def test_cannot_update_someone_else(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        bob = make_user(db_session, username="bob")
        login_as(bob)

        resp = test_client.put(f"{BASE}/{alice.id}", json={"username": "hacked"})

        assert resp.status_code == 403

    def test_cannot_delete_someone_else(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        bob = make_user(db_session, username="bob")
        login_as(bob)

        resp = test_client.delete(f"{BASE}/{alice.id}")

        assert resp.status_code == 403

    def test_missing_target_is_404(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="alice"))

        assert test_client.delete(f"{BASE}/999999").status_code == 404

    def test_override_ignores_missing_header(self, test_client, db_session, login_as):
        # Demonstrates Quiz 7 #1: oauth2_scheme never runs, so no header is needed.
        # This is exactly why the override must never be used to test 401s.
        login_as(make_user(db_session, username="alice"))

        resp = test_client.get(f"{BASE}/me")

        assert resp.status_code == 200
