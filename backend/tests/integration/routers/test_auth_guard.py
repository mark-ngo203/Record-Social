"""
Authentication guard: every endpoint requires a token unless it is explicitly public.

These tests use real anonymous requests (no Authorization header, no dependency
override). They catch an endpoint that forgot `current_user: CurrentUser`, which
override-based tests can never notice.

The check is secure by default: new routes are discovered automatically and must
return 401 without a token. To make a route public on purpose, add it to PUBLIC_ROUTES.
"""
import re

import pytest
from fastapi.routing import APIRoute

from app.main import app

PUBLIC_ROUTES = {
    ("GET", "/health"),  # called by deploys, which have no account; only says if the app is up
    ("POST", "/api/v1/auth/login"),  # can't require a token to get a token
    ("POST", "/api/v1/users/"),      # registration
    ("GET", "/api/v1/users/{user_id}"),  # public profile
    ("GET", "/api/v1/groups/{group_id}"),  # public group info (revisit if private groups are added)
}


def _all_api_routes() -> list[tuple[str, str]]:
    return sorted(
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    )


PROTECTED_ROUTES = [r for r in _all_api_routes() if r not in PUBLIC_ROUTES]


def _fill_path_params(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def test_public_routes_all_exist():
    # Catches a typo or stale entry in PUBLIC_ROUTES silently exempting nothing.
    assert PUBLIC_ROUTES.issubset(_all_api_routes())


def test_known_protected_routes_are_discovered():
    for route in [
        ("POST", "/api/v1/auth/logout"),
        ("GET", "/api/v1/users/me"),
        ("PUT", "/api/v1/users/{user_id}"),
        ("DELETE", "/api/v1/users/{user_id}"),
        ("POST", "/api/v1/groups/"),
        ("DELETE", "/api/v1/groups/{group_id}"),
        ("POST", "/api/v1/groups/{group_id}/members"),
        ("DELETE", "/api/v1/groups/{group_id}/members/me"),
        ("GET", "/api/v1/groups/me"),
    ]:
        assert route in PROTECTED_ROUTES


@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES, ids=lambda v: str(v))
def test_protected_route_rejects_anonymous_request(test_client, method, path):
    resp = test_client.request(method, _fill_path_params(path), json={})

    assert resp.status_code == 401, f"{method} {path} is reachable without a token"
    assert resp.headers["WWW-Authenticate"] == "Bearer"
