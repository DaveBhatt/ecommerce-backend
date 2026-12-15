import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.core.config import settings


def generate_refresh_token() -> str:
    """Generate a cryptographically secure refresh token."""
    return secrets.token_urlsafe(64)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hash of a refresh token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_refresh_token_expiry() -> datetime:
    """Calculate refresh-token expiry using configured lifetime."""
    return datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )


def is_refresh_token_expired(expires_at: datetime) -> bool:
    """Check whether a refresh token has expired."""
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    return datetime.now(timezone.utc) >= expires_at


def generate_token_family_id() -> UUID:
    """Generate an identifier for a refresh-token family."""
    return UUID(bytes=secrets.token_bytes(16), version=4)
