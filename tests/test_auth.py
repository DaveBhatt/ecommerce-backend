from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import AsyncClient
from jose import jwt
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.refresh_tokens import hash_refresh_token
from app.core.security import verify_access_token
from app.models import RefreshToken, User


@pytest.mark.anyio
async def test_register_user_success(client: AsyncClient):
    """Test successful user registration"""

    payload = {
        "email": "testuser@example.com",
        "username": "testuser",
        "password": "StrongPassword123",
        "full_name": "Test User",
    }

    response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert response.status_code == 201
    data = response.json()

    assert data["email"] == payload["email"]
    assert data["username"] == payload["username"]
    assert data["full_name"] == payload["full_name"]

    assert "id" in data
    assert data["is_active"] is True
    assert data["roles"] == ["CUSTOMER"]
    assert "is_superuser" not in data

    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.anyio
async def test_register_user_duplicate_email(client: AsyncClient):
    """Test registration with asn already registered email."""

    first_user = {
        "email": "duplicate@example.com",
        "username": "firstuser",
        "password": "StrongPassword123",
        "full_name": "First User",
    }

    second_user = {
        "email": "duplicate@example.com",
        "username": "seconduser",
        "password": "StrongPassword123",
        "full_name": "Second User",
    }

    # Register the first user.
    first_response = await client.post(
        "/api/v1/auth/register",
        json=first_user,
    )

    assert first_response.status_code == 201

    # Attempt to register another user with the same email.
    second_response = await client.post(
        "/api/v1/auth/register",
        json=second_user,
    )

    assert second_response.status_code == 409

    assert second_response.headers["content-type"].startswith(
        "application/problem+json"
    )
    """
    RFC 9457 uses application/problem+json
    This tells API clients that the response contains a Problem Details
    document rather than an ordinary JSON success reponse.
    """
    assert second_response.json() == {
        "type": "about:blank",
        "title": "Conflict",
        "status": 409,
        "detail": "Email already registered",
        "instance": "/api/v1/auth/register",
        "code": "HTTP_ERROR",
    }


@pytest.mark.anyio
async def test_get_current_user_requires_authentication(
    client: AsyncClient,
):
    """Protected endpoint should reject requests without authentication."""

    response = await client.get("api/v1/users/me")

    assert response.status_code == 401

    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 401
    assert data["title"] == "Unauthorized"
    assert data["instance"] == "/api/v1/users/me"


@pytest.mark.anyio
async def test_get_current_user_rejects_invalid_token(
    client: AsyncClient,
):
    """Protected endpoint should reject an invalid JWT."""

    response = await client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": "Bearer invalid.jwt.token",
        },
    )

    assert response.status_code == 401

    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 401
    assert data["detail"] == "Invalid authentication credentials"


@pytest.mark.anyio
async def test_login_user_success(
    client: AsyncClient,
):
    """Test successful login returns a JWT access token."""

    user_payload = {
        "email": "loginuser@example.com",
        "username": "loginuser",
        "password": "StrongPassword123",
        "full_name": "Login User",
    }

    # Register the user first
    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_payload,
    )

    assert register_response.status_code == 201

    # Login using the registered credentials.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert login_response.status_code == 200

    data = login_response.json()

    assert "access_token" in data
    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert "refresh_token" in data
    assert data["refresh_token"]
    assert data["refresh_token"] != data["access_token"]


@pytest.mark.anyio
async def test_login_user_invalid_password(client: AsyncClient):
    """Test login with an incorrect password."""

    user_payload = {
        "email": "invalidlogin@example.com",
        "username": "invalidlogin",
        "password": "StrongPassword123",
        "full_name": "Invalid Login",
    }

    # Register the user.
    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_payload,
    )

    assert register_response.status_code == 201

    # Attempt login with an incorrect password.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_payload["email"],
            "password": "WrongPassword123",
        },
    )

    assert login_response.status_code == 401

    assert login_response.headers["content-type"].startswith("application/problem+json")

    data = login_response.json()

    assert data["status"] == 401
    assert data["detail"] == "Invalid email or password"


@pytest.mark.anyio
async def test_login_user_nonexistent_email(client: AsyncClient):
    """Test login with an email that is not registered."""

    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "nonexistent@example.com",
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == 401

    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 401
    assert data["detail"] == "Invalid email or password"


@pytest.mark.anyio
async def test_get_current_user_rejects_expired_token(client: AsyncClient):
    """Test that an expired JWT cannot access protected endpoints."""

    expired_payload = {
        "sub": str(uuid4()),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
    }

    expired_token = jwt.encode(
        expired_payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    response = await client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {expired_token}",
        },
    )

    assert response.status_code == 401

    assert response.headers["content-type"].startswith("application/problem+json")

    data = response.json()

    assert data["status"] == 401
    assert data["detail"] == "Invalid authentication credentials"


@pytest.mark.anyio
async def test_inactive_user_cannot_login(
    client: AsyncClient,
    db: AsyncSession,
):
    """Test that an inactive user cannot login"""

    user_payload = {
        "email": "inactive@example.com",
        "username": "inactiveuser",
        "password": "StrongPassword123",
        "full_name": "Inactive User",
    }

    # Register the user.
    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_payload,
    )

    assert register_response.status_code == 201

    user_id = register_response.json()["id"]

    # Deactivate the user directly in the test database.
    await db.execute(update(User).where(User.id == user_id).values(is_active=False))

    await db.flush()

    # Inactive user can't be logged in.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert login_response.status_code == 401
    assert login_response.json()["detail"] == "Invalid email or password"


@pytest.mark.anyio
async def test_inactive_user_cannot_access_protected_endpoint(
    client: AsyncClient,
    db: AsyncSession,
):
    """Previously issued tokens must not work after account deactivation."""

    user_payload = {
        "email": "inactive-protected@example.com",
        "username": "inactiveprotected",
        "password": "StrongPassword123",
        "full_name": "Inactive User",
    }

    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_payload,
    )

    assert register_response.status_code == 201

    # Obtain a token while the account is active.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert login_response.status_code == 200

    access_token = login_response.json()["access_token"]
    user_id = register_response.json()["id"]

    # Deactivate the account after issuing the token.
    await db.execute(update(User).where(User.id == user_id).values(is_active=False))

    await db.flush()

    response = await client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 403

    data = response.json()

    assert data["status"] == 403
    assert data["detail"] == "Inactive user"


@pytest.mark.anyio
async def test_authenticated_user_can_access_profile(client: AsyncClient):
    """Test that an authenticated user can access their own profile."""

    user_payload = {
        "email": "profile@example.com",
        "username": "profileuser",
        "password": "StrongPassword123",
        "full_name": "Profile User",
    }

    # Register the user.
    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_payload,
    )

    assert register_response.status_code == 201

    # Login and obtain access token.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        },
    )

    assert login_response.status_code == 200

    access_token = login_response.json()["access_token"]

    # Access the authenticated user's profile.
    response = await client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["email"] == user_payload["email"]
    assert data["username"] == user_payload["username"]
    assert data["full_name"] == user_payload["full_name"]
    assert data["is_active"] is True
    assert "roles" in data
    assert data["roles"] == ["CUSTOMER"]
    assert "is_superuser" not in data


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"sub": "not-a-valid-uuid"},
        {"sub": 12345},
    ],
    ids=[
        "missing-subject",
        "invalid-subject",
        "non-string-subject",
    ],
)
async def test_get_current_user_rejects_invalid_token_claims(
    client: AsyncClient,
    payload: dict,
):
    """Reject validly signed JWTs with invalid subject claims."""

    token = jwt.encode(
        {
            **payload,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    response = await client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401

    data = response.json()

    assert data["status"] == 401
    assert data["detail"] == "Invalid authentication credentials"


def test_access_token_without_expiration_is_rejected():
    """Access tokens without an expiration claim must be rejected."""

    payload = {
        "sub": str(uuid4()),
    }

    token = jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    with pytest.raises(ValueError, match="Invalid token"):
        verify_access_token(token)


@pytest.mark.anyio
async def test_login_upgrades_legacy_bcrypt_hash(client, db: AsyncSession):
    """Successful login should upgrade a legacy bcrypt hash to Argon2id."""

    payload = {
        "email": "legacyuser@example.com",
        "username": "legacyuser",
        "password": "LegacyPassword123!",
        "full_name": "Legacy User",
    }

    # Register the user normally.
    register_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert register_response.status_code == 201

    # Retrieve the newly registered user.
    result = await db.execute(select(User).where(User.email == payload["email"]))
    user = result.scalar_one()

    # Simulate a password hash created by the legacy bcrypt system.
    legacy_hash = BcryptHasher().hash(payload["password"])
    user.hashed_password = legacy_hash

    await db.flush()

    assert user.hashed_password.startswith("$2")

    # Authenticate using the original password.
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    assert login_response.status_code == 200

    # Verify that the stored password hash was upgraded.
    await db.refresh(user)

    assert user.hashed_password.startswith("$argon2id$")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "password",
    [
        "",
        "A" * 129,
    ],
)
async def test_login_rejects_invalid_password_length(
    client: AsyncClient,
    password: str,
):
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "validation@example.com",
            "password": password,
        },
    )

    assert response.status_code == 422
    assert response.json()["status"] == 422


@pytest.mark.anyio
@pytest.mark.parametrize(
    "username",
    [
        "ab",
        "   ",
        "a" * 51,
    ],
)
async def test_registration_rejects_invalid_username(
    client: AsyncClient,
    username: str,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "invalidusername@example.com",
            "username": username,
            "password": "StrongPassword123!",
            "full_name": "Invalid Username",
        },
    )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_registration_strips_username_whitespace(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "normalized@example.com",
            "username": "  normalizeduser  ",
            "password": "StrongPassword123!",
            "full_name": "Normalized User",
        },
    )

    assert response.status_code == 201
    assert response.json()["username"] == "normalizeduser"


@pytest.mark.anyio
async def test_registration_normalizes_email(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "  JOHN@EXAMPLE.COM  ",
            "username": "emailnormalized",
            "password": "StrongPassword123!",
            "full_name": "Email Normalization",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == "john@example.com"


@pytest.mark.anyio
async def test_login_normalizes_email(
    client: AsyncClient,
):
    payload = {
        "email": "john@example.com",
        "username": "loginormalized",
        "password": "StrongPassword123!",
        "full_name": "Login Normalization",
    }

    register_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert register_response.status_code == 201

    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "  JOHN@EXAMPLE.COM  ",
            "password": payload["password"],
        },
    )

    assert login_response.status_code == 200
    assert "access_token" in login_response.json()
    assert "refresh_token" in login_response.json()


@pytest.mark.anyio
async def test_registration_strips_full_name_whitespace(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "fullname@example.com",
            "username": "fullnameuser",
            "password": "StrongPassword123!",
            "full_name": "  John Doe  ",
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] == "John Doe"


@pytest.mark.anyio
async def test_registration_converts_blank_full_name_to_none(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "blankname@example.com",
            "username": "blanknameuser",
            "password": "StrongPassword123!",
            "full_name": "   ",
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] is None


@pytest.mark.anyio
async def test_refresh_token_rotation(client: AsyncClient, db: AsyncSession):
    """A valid refresh token should be rotated successfully."""

    payload = {
        "email": "refresh@example.com",
        "username": "refreshuser",
        "password": "StrongPassword123!",
    }

    register = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    assert register.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )
    assert login.status_code == 200

    original_tokens = login.json()
    original_refresh_token = original_tokens["refresh_token"]

    # Confirm that the database stores only the token hash.
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(original_refresh_token)
        )
    )
    original_record = result.scalar_one()

    assert original_record.token_hash != original_refresh_token

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_refresh_token},
    )

    assert response.status_code == 200

    new_tokens = response.json()

    assert new_tokens["access_token"]
    assert new_tokens["refresh_token"]
    assert new_tokens["token_type"] == "bearer"

    assert new_tokens["refresh_token"] != original_refresh_token

    await db.refresh(original_record)

    assert original_record.revoked_at is not None
    assert original_record.replaced_by_id is not None


@pytest.mark.anyio
async def test_reused_refresh_token_revokes_token_family(
    client: AsyncClient,
    db: AsyncSession,
):
    """Reusing an old refresh token should revoke its entire family."""

    payload = {
        "email": "reuse@example.com",
        "username": "reuseuser",
        "password": "StrongPassword123!",
    }

    await client.post("/api/v1/auth/register", json=payload)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    original_token = login.json()["refresh_token"]

    first_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_token},
    )

    assert first_refresh.status_code == 200

    # Attempt to reuse the original token.
    replay_response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_token},
    )

    assert replay_response.status_code == 401

    original_hash = hash_refresh_token(original_token)

    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == original_hash)
    )
    original_record = result.scalar_one()

    family_result = await db.execute(
        select(RefreshToken).where(RefreshToken.family_id == original_record.family_id)
    )
    family_tokens = family_result.scalars().all()

    assert len(family_tokens) == 2
    assert all(token.revoked_at is not None for token in family_tokens)


@pytest.mark.anyio
async def test_expired_refresh_token_is_rejected(
    client: AsyncClient,
    db: AsyncSession,
):
    """An expired refresh token must not be accepted."""

    payload = {
        "email": "expiredrefresh@example.com",
        "username": "expiredrefresh",
        "password": "StrongPassword123!",
    }

    await client.post("/api/v1/auth/register", json=payload)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    refresh_token = login.json()["refresh_token"]

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_token)
        )
    )
    record = result.scalar_one()

    record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db.flush()

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 401


@pytest.mark.anyio
async def test_logout_revokes_refresh_token(
    client: AsyncClient,
    db: AsyncSession,
):
    """Logout should revoke the supplied refresh token."""

    payload = {
        "email": "logout@example.com",
        "username": "logoutuser",
        "password": "StrongPassword123!",
    }

    await client.post("/api/v1/auth/register", json=payload)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    refresh_token = login.json()["refresh_token"]

    response = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 204
    assert response.content == b""

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_token)
        )
    )
    record = result.scalar_one()

    assert record.revoked_at is not None

    # The revoked token cannot be used again.
    refresh_response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert refresh_response.status_code == 401


@pytest.mark.anyio
async def test_repeated_logout_is_successful(client: AsyncClient):
    """Repeated logout requests should remain successful."""

    payload = {
        "email": "repeatlogout@example.com",
        "username": "repeatlogout",
        "password": "StrongPassword123!",
    }

    await client.post("/api/v1/auth/register", json=payload)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    refresh_token = login.json()["refresh_token"]

    logout_payload = {"refresh_token": refresh_token}

    first_response = await client.post(
        "/api/v1/auth/logout",
        json=logout_payload,
    )

    second_response = await client.post(
        "/api/v1/auth/logout",
        json=logout_payload,
    )

    assert first_response.status_code == 204
    assert second_response.status_code == 204


@pytest.mark.anyio
async def test_inactive_user_cannot_refresh_tokens(
    client: AsyncClient,
    db: AsyncSession,
):
    """An inactive user must not be able to refresh their tokens."""

    payload = {
        "email": "inactive_refresh@example.com",
        "username": "inactive_refresh",
        "password": "StrongPassword123!",
    }

    register = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    assert register.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )
    assert login.status_code == 200

    raw_token = login.json()["refresh_token"]

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(raw_token)
        )
    )
    original_token = result.scalar_one()
    family_id = original_token.family_id

    # Deactivate the user.
    await db.execute(
        update(User).where(User.email == payload["email"]).values(is_active=False)
    )
    await db.commit()

    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": raw_token},
    )

    assert response.status_code == 401

    # Verify that the entire token family was revoked.
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.family_id == family_id)
    )
    family_tokens = result.scalars().all()

    assert family_tokens
    assert all(token.revoked_at is not None for token in family_tokens)


@pytest.mark.anyio
async def test_login_sets_configured_refresh_token_expiry(
    client: AsyncClient,
    db: AsyncSession,
):
    """Login should persist refresh-token expiry using configured days."""

    payload = {
        "email": "expiry@example.com",
        "username": "expiryuser",
        "password": "StrongPassword123!",
    }

    register = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    assert register.status_code == 201

    before_login = datetime.now(timezone.utc)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    after_login = datetime.now(timezone.utc)

    assert login.status_code == 200

    raw_token = login.json()["refresh_token"]

    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(raw_token)
        )
    )
    refresh_token = result.scalar_one()

    expected_days = settings.REFRESH_TOKEN_EXPIRE_DAYS

    earliest_expiry = before_login + timedelta(days=expected_days)
    latest_expiry = after_login + timedelta(days=expected_days)

    assert earliest_expiry <= refresh_token.expires_at <= latest_expiry


async def test_logout_with_rotated_token_revokes_entire_family(
    client: AsyncClient,
    db: AsyncSession,
):
    """Logging out with an old rotated token should revoke its entire family."""

    payload = {
        "email": "logout-rotated@example.com",
        "username": "logoutrotated",
        "password": "StrongPassword123!",
    }

    await client.post("/api/v1/auth/register", json=payload)

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )
    assert login.status_code == 200

    original_token = login.json()["refresh_token"]

    # Rotate token A and obtain replacement token B.
    refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_token},
    )
    assert refresh.status_code == 200

    replacement_token = refresh.json()["refresh_token"]

    # Submit the old, already-rotated token to logout.
    logout = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": original_token},
    )
    assert logout.status_code == 204

    # Both tokens must now be revoked.
    token_hashes = [
        hash_refresh_token(original_token),
        hash_refresh_token(replacement_token),
    ]

    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash.in_(token_hashes))
        .execution_options(populate_existing=True)
    )
    records = result.scalars().all()

    assert len(records) == 2
    assert all(record.revoked_at is not None for record in records)

    # The replacement token must no longer work.
    replacement_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": replacement_token},
    )
    assert replacement_refresh.status_code == 401
