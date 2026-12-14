from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user import User
from app.models.user_role import UserRole


class UserRepository:
    async def get_by_email(
        self,
        db: AsyncSession,
        email: str,
    ) -> User | None:

        result = await db.execute(select(User).where(User.email == email))

        return result.scalar_one_or_none()

    async def get_by_username(
        self,
        db: AsyncSession,
        username: str,
    ) -> User | None:

        result = await db.execute(select(User).where(User.username == username))

        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, user: User) -> User:

        db.add(user)
        await db.flush()

        return user

    async def get_by_id(
        self,
        db: AsyncSession,
        user_id: UUID,
    ) -> User | None:

        result = await db.execute(select(User).where(User.id == user_id))

        return result.scalar_one_or_none()

    async def get_by_id_with_roles(
        self,
        db: AsyncSession,
        user_id: UUID,
    ) -> User | None:
        """Retrieve a user with their assigned roles eagerly loaded"""

        result = await db.execute(
            select(User)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
            .where(User.id == user_id)
        )

        return result.scalar_one_or_none()


user_repository = UserRepository()
