import pytest
from pydantic import ValidationError

from app.schemas.user import UserCreate, UserLogin

VALID_USER_DATA = {
    "email": "john@example.com",
    "username": "johndoe",
    "password": "SecurePassword123!",
    "full_name": "John Doe",
}


@pytest.mark.parametrize(
    "email",
    [
        "invalid-email",
        "missing-domain@",
        "@example.com",
        "john example.com",
    ],
)
def test_user_create_rejects_invalid_email(email: str):
    payload = {
        **VALID_USER_DATA,
        "email": email,
    }

    with pytest.raises(ValidationError):
        UserCreate(**payload)


@pytest.mark.parametrize(
    "email",
    [
        "invalid-email",
        "missing-domain@",
        "@example.com",
    ],
)
def test_user_login_rejects_invalid_email(email: str):
    with pytest.raises(ValidationError):
        UserLogin(
            email=email,
            password="SecurePassword123!",
        )


@pytest.mark.parametrize(
    "password",
    [
        "Short1!",
        "A" * 129,
    ],
    ids=[
        "password-too-short",
        "password-too-long",
    ],
)
def test_user_create_rejects_invalid_password_length(password: str):
    payload = {
        **VALID_USER_DATA,
        "password": password,
    }

    with pytest.raises(ValidationError):
        UserCreate(**payload)


@pytest.mark.parametrize(
    "full_name",
    [
        "A" * 101,
    ],
)
def test_user_create_rejects_invalid_full_name(full_name: str):
    payload = {
        **VALID_USER_DATA,
        "full_name": full_name,
    }

    with pytest.raises(ValidationError):
        UserCreate(**payload)


def test_user_create_accepts_password_length_boundaries():
    for password in ("A" * 8, "A" * 128):
        payload = {
            **VALID_USER_DATA,
            "password": password,
        }

        user = UserCreate(**payload)

        assert user.password == password
