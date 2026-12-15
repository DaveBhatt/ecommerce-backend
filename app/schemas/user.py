from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)


def normalize_email(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip().lower()
    return value


EmailAddress = Annotated[
    EmailStr,
    BeforeValidator(normalize_email),
]


class UserCreate(BaseModel):
    email: EmailAddress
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
    email: EmailAddress
    password: str = Field(min_length=1, max_length=128)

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

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440002",
                    "email": "john@example.com",
                    "username": "johndoe",
                    "full_name": "John Doe",
                    "is_active": True,
                    "roles": ["CUSTOMER"],
                }
            ]
        },
    )


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "access_token": "<jwt-access-token>",
                    "refresh_token": "<opaque-refresh-token>",
                    "token_type": "bearer",
                }
            ]
        }
    )


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(
        min_length=32,
        max_length=512,
        description="The refresh token issued during authentication.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "refresh_token": "<opaque-refresh-token>",
                }
            ]
        }
    )
