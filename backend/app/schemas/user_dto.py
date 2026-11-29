from datetime import datetime

from pydantic import BaseModel, Field, SecretStr


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    # SecretStr masks the value as '**********' in repr/logs; read it with .get_secret_value().
    # max_length caps how much work Argon2 can be forced to do per request.
    password: SecretStr = Field(min_length=8, max_length=128)

class UserUpdateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=20)

class UserResponse(BaseModel):
    id: int
    username: str
    created_at: datetime

    # Look into class attributes to match with DTO
    model_config = {"from_attributes": True}

class UserUpdateResponse(BaseModel):
    id: int
    username: str
    updated_at: datetime

    model_config = {"from_attributes": True}
