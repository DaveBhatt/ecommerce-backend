from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

# Argon2id is preferred for new password hashes.
# Bcrypt remains available to verify existing password hashes.
password_hasher = PasswordHash(
    (
        Argon2Hasher(),
        BcryptHasher(),
    )
)


def hash_password(password: str) -> str:
    """Hash a password using the preferred Argon2id algorithm."""
    return password_hasher.hash(password)

def verify_password_and_update(
    plain_password: str,
    hashed_password: str,
) -> tuple[bool, str | None]:
    """
    Verify a password and return an upgraded hash when necessary.

    Existing bcrypt hashes can be upgraded to Argon2id
    after successful authentication.
    """
    return password_hasher.verify_and_update(
        plain_password,
        hashed_password,
    )

def create_access_token(data: Mapping[str, Any]) -> str:
    if not isinstance(data.get("sub"), str) or not data["sub"].strip():
        raise ValueError("Token subject must be a non-empty string.")

    to_encode = dict(data)

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    # Always generate the expiration server-side.
    to_encode["exp"] = expire

    return jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def verify_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={
                "require_exp": True,
            },
        )

        return payload

    except JWTError as exc:
        raise ValueError("Invalid token.") from exc


def get_security_headers(scheme: str) -> dict[str, str]:
    """
    Return standard HTTP security headers.

    HSTS is included only for HTTPS requests.
    """

    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": (
            "geolocation=(), camera=(), microphone=()"
        ),
    }

    if scheme == "https":
        headers["Strict-Transport-Security"] = "max-age=31536000"

    return headers
