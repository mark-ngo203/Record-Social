"""
Integration tests for /api/v1/groups.

Business rules use the `login_as` override (who is asking matters, how they
authenticated doesn't). Anonymous 401s are covered by test_auth_guard.py.
One end-to-end test at the bottom goes through real register/login/token.
"""
from types import SimpleNamespace

from app.models.group import Group
from app.models.group_user import GroupUser
from tests.auth_helpers import auth_headers
from tests.factories import make_group, make_group_user, make_user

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


class TestListMyGroups:

    def test_returns_only_groups_current_user_is_member_of(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        mine = make_group(db_session, name="bobs group")
        other = make_group(db_session, name="other group")
        make_group_user(db_session, bob, mine)
        make_group_user(db_session, make_user(db_session), other)
        login_as(bob)

        resp = test_client.get(f"{BASE}/me")

        assert resp.status_code == 200
        assert [g["name"] for g in resp.json()] == ["bobs group"]

    def test_returns_empty_list_when_not_a_member_of_any_group(self, test_client, db_session, login_as):
        make_group(db_session)
        login_as(make_user(db_session, username="bob"))

        resp = test_client.get(f"{BASE}/me")

        assert resp.status_code == 200
        assert resp.json() == []

    def test_does_not_shadow_get_group_by_id(self, test_client, db_session):
        group = make_group(db_session, name="by id group")

        assert test_client.get(f"{BASE}/{group.id}").json()["name"] == "by id group"

    def test_with_real_token(self, test_client, db_session):
        bob = make_user(db_session, username="bob")
        make_group_user(db_session, bob, make_group(db_session, name="bobs group"))

        assert test_client.get(f"{BASE}/me").status_code == 401
        resp = test_client.get(f"{BASE}/me", headers=auth_headers(bob.id))
        assert resp.status_code == 200
        assert [g["name"] for g in resp.json()] == ["bobs group"]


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


def _membership(db_session, group_id: int, user_id: int) -> GroupUser | None:
    db_session.expire_all()
    return db_session.get(GroupUser, {"user_id": user_id, "group_id": group_id})


class TestJoinGroup:

    def test_returns_201_and_adds_current_user(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        group = make_group(db_session)
        login_as(bob)

        resp = test_client.post(f"{BASE}/{group.id}/members")

        assert resp.status_code == 201
        assert resp.json() == {"group_id": group.id, "user_id": bob.id, "name": "bob", "role": "member"}
        assert _membership(db_session, group.id, bob.id) is not None

    def test_user_id_in_body_is_ignored(self, test_client, db_session, login_as):
        # Mass assignment attempt: try to sign someone else up for the group.
        bob = make_user(db_session, username="bob")
        victim = make_user(db_session, username="victim")
        group = make_group(db_session)
        login_as(bob)

        resp = test_client.post(f"{BASE}/{group.id}/members", json={"user_id": victim.id})

        assert resp.status_code == 201
        assert resp.json()["user_id"] == bob.id
        assert _membership(db_session, group.id, victim.id) is None

    def test_owner_is_already_a_member_of_created_group(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        login_as(alice)
        group_id = test_client.post(f"{BASE}/", json=_group_payload()).json()["id"]

        resp = test_client.post(f"{BASE}/{group_id}/members")

        assert resp.status_code == 409
        assert resp.json() == {"detail": f"Already a member of group with id {group_id}"}
        assert _membership(db_session, group_id, alice.id).role == "owner"

    def test_owner_counts_towards_max_members(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="alice"))
        group_id = test_client.post(f"{BASE}/", json=_group_payload(max_members=1)).json()["id"]
        login_as(make_user(db_session, username="bob"))

        resp = test_client.post(f"{BASE}/{group_id}/members")

        assert resp.status_code == 409
        assert resp.json() == {"detail": f"Group with id {group_id} is full"}

    def test_already_member_returns_409(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        group = make_group(db_session)
        make_group_user(db_session, bob, group)
        db_session.commit()  # persist setup: the 409 path rolls back, which would discard flushed-only rows
        login_as(bob)

        resp = test_client.post(f"{BASE}/{group.id}/members")

        assert resp.status_code == 409
        assert db_session.query(GroupUser).filter(GroupUser.group_id == group.id).count() == 1

    def test_full_group_returns_409(self, test_client, db_session, login_as):
        group = make_group(db_session, max_members=1)
        make_group_user(db_session, make_user(db_session), group)
        bob = make_user(db_session, username="bob")
        db_session.commit()  # persist setup: the 409 path rolls back, which would discard flushed-only rows
        login_as(bob)

        resp = test_client.post(f"{BASE}/{group.id}/members")

        assert resp.status_code == 409
        assert resp.json() == {"detail": f"Group with id {group.id} is full"}
        assert db_session.query(GroupUser).filter(GroupUser.group_id == group.id).count() == 1

    def test_can_join_more_than_one_group(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        first, second = make_group(db_session), make_group(db_session)
        login_as(bob)

        assert test_client.post(f"{BASE}/{first.id}/members").status_code == 201
        assert test_client.post(f"{BASE}/{second.id}/members").status_code == 201

    def test_missing_group_returns_404(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="bob"))

        assert test_client.post(f"{BASE}/999999/members").status_code == 404


class TestLeaveGroup:

    def test_member_can_leave(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        group = make_group(db_session)
        make_group_user(db_session, bob, group)
        login_as(bob)

        resp = test_client.delete(f"{BASE}/{group.id}/members/me")

        assert resp.status_code == 204
        assert _membership(db_session, group.id, bob.id) is None

    def test_leaving_does_not_remove_other_members(self, test_client, db_session, login_as):
        bob = make_user(db_session, username="bob")
        carol = make_user(db_session, username="carol")
        group = make_group(db_session)
        make_group_user(db_session, bob, group)
        make_group_user(db_session, carol, group)
        login_as(bob)

        test_client.delete(f"{BASE}/{group.id}/members/me")

        assert _membership(db_session, group.id, carol.id) is not None

    def test_owner_gets_403(self, test_client, db_session, login_as):
        alice = make_user(db_session, username="alice")
        group = make_group(db_session, owner=alice)
        make_group_user(db_session, alice, group, role="owner")
        login_as(alice)

        resp = test_client.delete(f"{BASE}/{group.id}/members/me")

        assert resp.status_code == 403
        assert resp.json() == {"detail": "The group owner cannot leave the group"}
        assert _membership(db_session, group.id, alice.id) is not None

    def test_non_member_returns_404(self, test_client, db_session, login_as):
        group = make_group(db_session)
        login_as(make_user(db_session, username="bob"))

        assert test_client.delete(f"{BASE}/{group.id}/members/me").status_code == 404

    def test_missing_group_returns_404(self, test_client, db_session, login_as):
        login_as(make_user(db_session, username="bob"))

        assert test_client.delete(f"{BASE}/999999/members/me").status_code == 404


class TestMembershipWithRealTokens:

    def test_join_then_leave_with_token(self, test_client, db_session):
        bob = make_user(db_session, username="bob")
        group = make_group(db_session)
        headers = auth_headers(bob.id)

        assert test_client.post(f"{BASE}/{group.id}/members").status_code == 401
        assert test_client.post(f"{BASE}/{group.id}/members", headers=headers).status_code == 201
        assert test_client.delete(f"{BASE}/{group.id}/members/me").status_code == 401
        assert test_client.delete(f"{BASE}/{group.id}/members/me", headers=headers).status_code == 204
        assert _membership(db_session, group.id, bob.id) is None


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
