import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.refresh_tokens import (
    generate_refresh_token,
    generate_token_family_id,
    get_refresh_token_expiry,
    hash_refresh_token,
)
from app.exceptions.auth import RefreshTokenReuseError
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.services.auth_service import auth_service


@pytest.mark.anyio
async def test_concurrent_refresh_requests_revoke_token_family(
    test_engine,
):
    """
    Two independent database sessions attempt to rotate
    the same refresh token simultaneously.

    Exactly one rotation should initially succeed.
    The second request should detect token reuse and
    revoke the entire token family.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    unique_id = uuid4().hex
    raw_token = generate_refresh_token()
    family_id = generate_token_family_id()

    # Create committed test records.
    async with session_factory() as setup_session:
        user = User(
            email=f"refresh-concurrent-{unique_id}@example.com",
            username=f"refresh-{unique_id[:16]}",
            hashed_password="test-hashed-password",
        )

        setup_session.add(user)
        await setup_session.flush()

        refresh_token = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_token),
            family_id=family_id,
            expires_at=get_refresh_token_expiry(),
        )

        setup_session.add(refresh_token)
        await setup_session.commit()

    # Synchronize both requests before rotation.
    ready = 0
    start_event = asyncio.Event()
    ready_lock = asyncio.Lock()

    async def attempt_rotation():
        nonlocal ready

        async with session_factory() as session:
            async with ready_lock:
                ready += 1

                if ready == 2:
                    start_event.set()

            await start_event.wait()

            try:
                return await auth_service.rotate_refresh_token(
                    session,
                    raw_token,
                )
            except RefreshTokenReuseError as exc:
                return exc

    try:
        results = await asyncio.gather(
            attempt_rotation(),
            attempt_rotation(),
        )

        successful_rotations = [
            result for result in results if isinstance(result, tuple)
        ]

        reuse_errors = [
            result for result in results if isinstance(result, RefreshTokenReuseError)
        ]

        assert len(successful_rotations) == 1
        assert len(reuse_errors) == 1

        # Verify that replay detection revoked the entire family.
        async with session_factory() as verification_session:
            result = await verification_session.execute(
                select(RefreshToken).where(RefreshToken.family_id == family_id)
            )

            family_tokens = list(result.scalars().all())

        assert len(family_tokens) == 2
        assert all(token.revoked_at is not None for token in family_tokens)

    finally:
        # Delete the test user; refresh tokens are removed by CASCADE.
        async with session_factory() as cleanup_session:
            await cleanup_session.delete(await cleanup_session.get(User, user.id))
            await cleanup_session.commit()
