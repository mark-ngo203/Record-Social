import datetime as dt

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.revoked_token import RevokedToken
from app.models.timestamps import utc_now


class RevokedTokenRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, jti: str, expires_at: dt.datetime) -> None:
        """Revoke a token. Revoking the same token twice, even at the same moment, is not an error."""
        # Expired tokens are rejected anyway. Deleting them here keeps the table small without a cleanup job.
        self.db.execute(delete(RevokedToken).where(RevokedToken.expires_at < utc_now()))
        self.db.execute(insert(RevokedToken).values(jti=jti, expires_at=expires_at).on_conflict_do_nothing())
        self.db.commit()

    def exists(self, jti: str) -> bool:
        return self.db.get(RevokedToken, jti) is not None
