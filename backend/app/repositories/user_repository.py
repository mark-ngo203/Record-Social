from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user_dto import UserUpdateRequest


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, username: str, password_hash: str) -> User:

        db_user = User(username=username, password_hash=password_hash)

        self.db.add(db_user)
        self.db.commit()
        self.db.refresh(db_user)

        return db_user

    def get_by_id(self, user_id: int) -> User:
        user = self.db.query(User).filter(User.id == user_id).one()

        return user

    def get_by_username(self, username: str) -> User | None:
        return self.db.query(User).filter(User.username == username).one_or_none()

    def update(self, user_id: int, user_data: UserUpdateRequest) -> User:
        db_user = self.get_by_id(user_id)

        update_data = user_data.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(db_user, key, value)

        self.db.commit()
        self.db.refresh(db_user)

        return db_user

    def delete(self, user_id: int) -> bool:
        db_user = self.get_by_id(user_id)

        self.db.delete(db_user)
        self.db.commit()

        return True
