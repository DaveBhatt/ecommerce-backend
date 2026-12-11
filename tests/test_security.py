import pytest

from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.security import (
    hash_password,
    verify_password_and_update,
)


def test_hash_password_uses_argon2id():
    password = "StrongPassword123!"

    hashed_password = hash_password(password)

    assert hashed_password.startswith("$argon2id$")


def test_verify_correct_password():
    password = "StrongPassword123!"
    hashed_password = hash_password(password)

    is_valid, updated_hash = verify_password_and_update(
        password,
        hashed_password,
    )

    assert is_valid is True
    assert updated_hash is None


def test_verify_incorrect_password():
    hashed_password = hash_password("StrongPassword123!")

    is_valid, updated_hash = verify_password_and_update(
        "WrongPassword123!",
        hashed_password,
    )

    assert is_valid is False
    assert updated_hash is None


def test_legacy_bcrypt_hash_is_upgraded():
    password = "LegacyPassword123!"

    legacy_hash = BcryptHasher().hash(password)

    is_valid, updated_hash = verify_password_and_update(
        password,
        legacy_hash,
    )

    assert is_valid is True
    assert updated_hash is not None
    assert updated_hash.startswith("$argon2id$")


def test_long_password_exceeding_bcrypt_limit():
    password = "A" * 128

    hashed_password = hash_password(password)

    is_valid, updated_hash = verify_password_and_update(
        password,
        hashed_password,
    )

    assert is_valid is True
    assert updated_hash is None