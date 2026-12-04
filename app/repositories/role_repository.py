from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.role import Role


class RoleRepository:

    async def get_by_name(
        self,
        db: AsyncSession,
        name: str,
    ) -> Role | None:

        result = await db.execute(
            select(Role).where(Role.name == name)
        )

        return result.scalar_one_or_none()


role_repository = RoleRepository()