"""
Guards against leaked auth overrides (Quiz 7 #3).

pytest runs tests in a file top to bottom, so the second test checks the
state the first one left behind.
"""
from app.api.deps import get_current_user
from app.main import app
from tests.factories import make_user


def test_1_sets_override(test_client, db_session, login_as):
    login_as(make_user(db_session, username="bob"))

    assert get_current_user in app.dependency_overrides


def test_2_override_did_not_leak(test_client):
    assert get_current_user not in app.dependency_overrides
    assert test_client.get("/api/v1/users/me").status_code == 401
