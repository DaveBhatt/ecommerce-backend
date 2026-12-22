from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole
from scripts.bootstrap_admin import bootstrap_admin, validate_target_database


@pytest.mark.anyio
async def test_bootstrap_admin_success(
    db: AsyncSession,
    registered_user: dict,
):
    user = await db.scalar(select(User).where(User.email == registered_user["email"]))

    assert user is not None

    result = await bootstrap_admin(db, user.email)

    assert result == "ADMIN role assigned successfully."

    admin_role = await db.scalar(select(Role).where(Role.name == "ADMIN"))

    assert admin_role is not None

    assignment = await db.scalar(
        select(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.role_id == admin_role.id,
        )
    )

    assert assignment is not None


@pytest.mark.anyio
async def test_bootstrap_admin_is_idempotent(
    db: AsyncSession,
    registered_user: dict,
):
    email = registered_user["email"]

    first_result = await bootstrap_admin(db, email)
    second_result = await bootstrap_admin(db, email)

    assert first_result == "ADMIN role assigned successfully."
    assert second_result == "This user already has the ADMIN role."

    user = await db.scalar(select(User).where(User.email == email))

    assert user is not None

    admin_role = await db.scalar(select(Role).where(Role.name == "ADMIN"))

    assert admin_role is not None

    assignments = await db.scalars(
        select(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.role_id == admin_role.id,
        )
    )

    assert len(assignments.all()) == 1


@pytest.mark.anyio
async def test_bootstrap_admin_rejects_inactive_user(
    db: AsyncSession,
    registered_user: dict,
):
    user = await db.scalar(select(User).where(User.email == registered_user["email"]))

    assert user is not None

    user.is_active = False
    await db.flush()

    with pytest.raises(
        RuntimeError,
        match="Cannot promote an inactive user",
    ):
        await bootstrap_admin(db, user.email)


@pytest.mark.anyio
async def test_bootstrap_admin_rejects_unknown_email(
    db: AsyncSession,
):
    with pytest.raises(
        RuntimeError,
        match="No user exists with that email address",
    ):
        await bootstrap_admin(db, "unknown@example.com")


@pytest.mark.anyio
async def test_bootstrap_admin_rejects_missing_admin_role(
    db: AsyncSession,
    registered_user: dict,
):
    admin_role = await db.scalar(select(Role).where(Role.name == "ADMIN"))

    assert admin_role is not None

    await db.delete(admin_role)
    await db.flush()

    with pytest.raises(
        RuntimeError,
        match="ADMIN role does not exist",
    ):
        await bootstrap_admin(
            db,
            registered_user["email"],
        )


# Database Validation Tests
def test_validate_target_database_success(monkeypatch):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost/ecommerce_db"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost/ecommerce_test_db"
            ),
        ),
    )

    result = validate_target_database()

    assert result == "ecommerce_db"


def test_validate_target_database_rejects_database_mismatch(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost/wrong_db"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="does not match POSTGRES_DB",
    ):
        validate_target_database()


def test_validate_target_database_rejects_test_database(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost/ecommerce_test_db"
            ),
            POSTGRES_DB="ecommerce_test_db",
            TEST_DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost/ecommerce_test_db"
            ),
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Refusing to bootstrap an administrator",
    ):
        validate_target_database()


def test_validate_target_database_rejects_test_name(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=(
                "postgresql+asyncpg://user:password@localhost/ecommerce_test_archive"
            ),
            POSTGRES_DB="ecommerce_test_archive",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Database name indicates a test database",
    ):
        validate_target_database()


def test_validate_target_database_rejects_missing_database_name(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="production",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="Database name could not be determined",
    ):
        validate_target_database()


def test_validate_target_database_rejects_non_production_environment(
    monkeypatch,
):
    monkeypatch.setattr(
        "scripts.bootstrap_admin.settings",
        SimpleNamespace(
            APP_ENV="development",
            DATABASE_URL=("postgresql+asyncpg://user:password@localhost/ecommerce_db"),
            POSTGRES_DB="ecommerce_db",
            TEST_DATABASE_URL=None,
        ),
    )

    with pytest.raises(
        RuntimeError,
        match="allowed only in production",
    ):
        validate_target_database()
