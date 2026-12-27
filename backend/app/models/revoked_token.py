import datetime as dt

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class RevokedToken(Base):
    """An access token that was logged out before it expired."""

    __tablename__ = "revoked_tokens"

    # The token's `jti` claim, never the token itself.
    jti: Mapped[str] = mapped_column(String(32), primary_key=True)

    # After this the token is rejected for being expired, so the row can be deleted.
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
