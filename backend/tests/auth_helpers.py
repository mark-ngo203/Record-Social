"""Helpers for making authenticated requests in tests."""
from app.core.security import create_access_token


def auth_headers(user_id: int) -> dict[str, str]:
    """Authorization header carrying a valid access token for `user_id`."""
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}
