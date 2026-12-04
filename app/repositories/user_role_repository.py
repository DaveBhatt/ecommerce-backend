from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_role import UserRole


class UserRoleRepository:

    async def create(
        self,
        db: AsyncSession,
        user_role: UserRole,
    ) -> UserRole:

        db.add(user_role)
        await db.flush()

        return user_role


user_role_repository = UserRoleRepository()