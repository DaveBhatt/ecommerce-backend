from typing import Annotated, Any
from uuid import UUID

from pydantic import (BaseModel,
                      EmailStr,
                      ConfigDict,
                      Field,
                      StringConstraints,
                      field_validator,)


def normalize_email(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip().lower()
    return value

class UserCreate(BaseModel):
    email: EmailStr
    username: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=3,
            max_length=50,
        ),
    ]
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=100)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_field(cls, value: Any) -> Any:
        return normalize_email(value)

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            normalized = value.strip()
            return normalized or None

        return value

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "john@example.com",
                    "username": "johndoe",
                    "password": "SecurePassword123!",
                    "full_name": "John Doe",
                }
            ]
        }
    )

class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_field(cls, value: Any) -> Any:
        return normalize_email(value)

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "john@example.com",
                    "password": "SecurePassword123!",
                }
            ]
        }
    )

class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    username: str
    full_name: str | None
    is_active: bool
    roles: list[str]

    model_config = ConfigDict(from_attributes=True) # This allows the model to be created from an ORM object, such as a SQLAlchemy model.

class Token(BaseModel):
    access_token: str
    token_type: str

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "access_token": "<jwt-access-token>",
                    "token_type": "bearer",
                }
            ]
        }
    )

