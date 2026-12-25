from sqlalchemy import select
from sqlalchemy.orm import Session


class HealthRepository:
    def __init__(self, db: Session):
        self.db = db

    def ping(self) -> None:
        """Run the cheapest possible query. Raises SQLAlchemyError if the database can't answer it."""
        self.db.execute(select(1))
