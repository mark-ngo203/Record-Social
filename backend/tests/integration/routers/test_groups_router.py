"""
Integration tests for /api/v1/groups.

Business rules use the `login_as` override (who is asking matters, how they
authenticated doesn't). Anonymous 401s are covered by test_auth_guard.py.
One end-to-end test at the bottom goes through real register/login/token.
"""
from types import SimpleNamespace

from app.models.group import Group
from tests.factories import make_group, make_user

BASE = "/api/v1/groups"
PASSWORD = "correct-horse-battery"


def _group_payload(name: str = "jazz club", **overrides) -> dict:
    return {"name": name, "max_members": 5, "album_event_duration": "weekly", **overrides}


class TestCreateGroup:

    def test_returns_201_and_owner_is_current_user(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        login_as(alice)

        resp = test_client.post(f"{BASE}/", json=_group_payload())

        assert resp.status_code == 201
        assert resp.json()["owner_id"] == alice.id
        assert resp.json()["name"] == "jazz club"

    def test_owner_id_in_body_is_ignored(self, test_client, db_session, login_as):
        # Mass assignment attempt: try to create a group owned by someone else.
        alice = make_user(db_session, username="alice")
        victim = make_user(db_session, username="victim")
        login_as(alice)

        resp = test_client.post(f"{BASE}/", json=_group_payload(owner_id=victim.id))

        assert resp.status_code == 201
        assert resp.json()["owner_id"] == alice.id

    def test_duplicate_name_returns_409(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="alice"))
        test_client.post(f"{BASE}/", json=_group_payload("dupe group"))

        resp = test_client.post(f"{BASE}/", json=_group_payload("dupe group"))

        assert resp.status_code == 409

    def test_invalid_payload_returns_422(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="alice"))

        resp = test_client.post(f"{BASE}/", json=_group_payload(max_members=99))

        assert resp.status_code == 422


class TestGetGroup:

    def test_public_without_token(self, test_client, db_session):
        group = make_group(db_session, name="public group")

        resp = test_client.get(f"{BASE}/{group.id}")

        assert resp.status_code == 200
        assert resp.json()["name"] == "public group"

    def test_missing_group_returns_404(self, test_client):
        assert test_client.get(f"{BASE}/999999").status_code == 404


class TestDeleteGroup:

    def test_owner_can_delete(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        group = make_group(db_session, owner=alice)
        login_as(alice)

        resp = test_client.delete(f"{BASE}/{group.id}")

        assert resp.status_code == 204
        assert test_client.get(f"{BASE}/{group.id}").status_code == 404

    def test_non_owner_gets_403(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        bob = make_user(db_session, username="bob")
        group = make_group(db_session, owner=alice)
        login_as(bob)

        resp = test_client.delete(f"{BASE}/{group.id}")

        assert resp.status_code == 403
        assert resp.json() == {"detail": "Only the group owner can perform this action"}

    def test_non_owner_does_not_delete_group(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        bob = make_user(db_session, username="bob")
        group = make_group(db_session, owner=alice)
        login_as(bob)

        test_client.delete(f"{BASE}/{group.id}")

        db_session.expire_all()
        assert db_session.get(Group, group.id) is not None

    def test_missing_group_returns_404_not_403(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="bob"))

        assert test_client.delete(f"{BASE}/999999").status_code == 404

    def test_actor_id_matching_group_id_does_not_grant_access(self, test_client, db_session, login_as):
        # Quiz 6b #2: the check compares group.owner_id, not the group's own id.
        alice = make_user(db_session, username="alice")
        group = make_group(db_session, owner=alice)
        if group.id == alice.id:  # make sure the two numbers differ
            group = make_group(db_session, owner=alice)
        assert group.id != alice.id

        login_as(SimpleNamespace(id=group.id))  # an actor whose user id equals the group id
        resp = test_client.delete(f"{BASE}/{group.id}")

        assert resp.status_code == 403


class TestGroupEndToEnd:

    def test_register_login_create_then_only_owner_can_delete(self, test_client):
        # Real tokens, no overrides: the whole chain from password to ownership check.
        for name in ("alice", "bob"):
            test_client.post("/api/v1/users/", json={"username": name, "password": PASSWORD})

        def token_for(username: str) -> dict:
            token = test_client.post(
                "/api/v1/auth/login", data={"username": username, "password": PASSWORD}
            ).json()["access_token"]
            return {"Authorization": f"Bearer {token}"}

        alice_headers, bob_headers = token_for("alice"), token_for("bob")

        group = test_client.post(f"{BASE}/", json=_group_payload(), headers=alice_headers).json()

        assert test_client.delete(f"{BASE}/{group['id']}").status_code == 401
        assert test_client.delete(f"{BASE}/{group['id']}", headers=bob_headers).status_code == 403
        assert test_client.delete(f"{BASE}/{group['id']}", headers=alice_headers).status_code == 204
        assert test_client.get(f"{BASE}/{group['id']}").status_code == 404
