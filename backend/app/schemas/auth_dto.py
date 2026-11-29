from typing import Literal

from pydantic import BaseModel


class Token(BaseModel):
    """OAuth 2.0 token response shape (RFC 6749 §5.1)."""
    access_token: str
    token_type: Literal["bearer"] = "bearer"
