from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    async def create(
        self,
        db: AsyncSession,
        refresh_token: RefreshToken,
    ) -> RefreshToken:
        """Add a refresh token to the current transaction."""

        db.add(refresh_token)
        await db.flush()

        return refresh_token

    async def lock_token_family(
        self,
        db: AsyncSession,
        family_id: UUID,
    ) -> None:
        """
        Acquire a transaction-level PostgreSQL advisory lock
        for a refresh-token family.

        All operations modifying tokens within the same family
        must acquire this lock before locking individual rows.
        """

        # Split the UUID into two signed 32-bit integers.
        key1 = (family_id.int >> 96) & 0xFFFFFFFF
        key2 = (family_id.int >> 64) & 0xFFFFFFFF

        # PostgreSQL advisory locks expect signed integers.
        if key1 >= 2**31:
            key1 -= 2**32

        if key2 >= 2**31:
            key2 -= 2**32

        await db.execute(
            select(
                func.pg_advisory_xact_lock(
                    key1,
                    key2,
                )
            )
        )

    async def get_by_hash(
        self,
        db: AsyncSession,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> RefreshToken | None:
        """
        Retrieve a refresh token using its SHA-256 hash.

        Optionally acquire a database row lock for atomic
        refresh-token rotation.
        """

        query = select(RefreshToken).where(RefreshToken.token_hash == token_hash)

        if for_update:
            query = query.with_for_update().execution_options(populate_existing=True)

        result = await db.execute(query)

        return result.scalar_one_or_none()

    async def get_by_family_id(
        self,
        db: AsyncSession,
        family_id: UUID,
        *,
        for_update: bool = False,
    ) -> list[RefreshToken]:
        """Retrieve all tokens belonging to a token family."""

        query = (
            select(RefreshToken)
            .where(RefreshToken.family_id == family_id)
            .order_by(RefreshToken.id)
        )

        if for_update:
            query = query.with_for_update()

        result = await db.execute(query)

        return list(result.scalars().all())

    async def save(
        self,
        db: AsyncSession,
    ) -> None:
        """Flush pending changes within the current transaction."""

        await db.flush()


refresh_token_repository = RefreshTokenRepository()
