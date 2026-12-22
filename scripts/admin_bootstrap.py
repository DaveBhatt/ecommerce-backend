from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


async def bootstrap_admin(db: AsyncSession, email: str) -> str:
    """Assign the ADMIN role to an existing active user."""

    user_result = await db.execute(select(User).where(User.email == email))
    user = user_result.scalar_one_or_none()

    if user is None:
        raise RuntimeError("No user exists with that email address.")

    if not user.is_active:
        raise RuntimeError("Cannot promote an inactive user to administrator.")

    role_result = await db.execute(select(Role).where(Role.name == "ADMIN"))
    admin_role = role_result.scalar_one_or_none()

    if admin_role is None:
        raise RuntimeError("ADMIN role does not exist. Apply the RBAC migration first.")

    assignment_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.role_id == admin_role.id,
        )
    )
    existing_assignment = assignment_result.scalar_one_or_none()

    if existing_assignment is not None:
        return "This user already has the ADMIN role."

    db.add(
        UserRole(
            user_id=user.id,
            role_id=admin_role.id,
            assigned_by_id=None,
        )
    )

    await db.flush()

    return "ADMIN role assigned successfully."
