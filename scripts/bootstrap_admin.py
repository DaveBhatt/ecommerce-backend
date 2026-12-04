import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.database.database import AsyncSessionLocal, async_engine
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


def validate_target_database() -> str:
    """Validate the configured database before allowing admin bootstrap."""

    database_url = make_url(settings.DATABASE_URL)
    database_name = database_url.database

    if not database_name:
        raise RuntimeError("Database name could not be determined.")

    if database_name != settings.POSTGRES_DB:
        raise RuntimeError(
            "DATABASE_URL database does not match POSTGRES_DB. "
            "Refusing to continue."
        )

    if settings.TEST_DATABASE_URL:
        test_database = make_url(
            settings.TEST_DATABASE_URL
        ).database

        if database_name == test_database:
            raise RuntimeError(
                "Refusing to bootstrap an administrator in the test database."
            )

    if "test" in database_name.lower().split("_"):
        raise RuntimeError(
            "Database name indicates a test database. Refusing to continue."
        )

    return database_name


async def bootstrap_admin(db: AsyncSession, email: str) -> str:
    """Assign the ADMIN role to an existing active user."""

    user_result = await db.execute(
        select(User).where(User.email == email)
    )
    user = user_result.scalar_one_or_none()

    if user is None:
        raise RuntimeError("No user exists with that email address.")

    if not user.is_active:
        raise RuntimeError(
            "Cannot promote an inactive user to administrator."
        )

    role_result = await db.execute(
        select(Role).where(Role.name == "ADMIN")
    )
    admin_role = role_result.scalar_one_or_none()

    if admin_role is None:
        raise RuntimeError(
            "ADMIN role does not exist. Apply the RBAC migration first."
        )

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


async def main() -> None:
    try:
        database_name = validate_target_database()

        print("\nAdministrator Bootstrap")
        print("-----------------------")
        print(f"Target database: {database_name}")

        email = input("Enter the existing user's email: ").strip().lower()

        if not email:
            print("Email is required. Aborting.")
            return

        confirmation = input(
            f"Type '{database_name}' to confirm the target database: "
        ).strip()

        if confirmation != database_name:
            print("Database confirmation failed. Aborting.")
            return

        confirmation = input(
            "Type PROMOTE to assign the ADMIN role: "
        ).strip()

        if confirmation != "PROMOTE":
            print("Operation cancelled.")
            return

        async with AsyncSessionLocal() as db:
            async with db.begin():
                result = await bootstrap_admin(db, email)
        print(f"\n{result}")

    finally:
        await async_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())