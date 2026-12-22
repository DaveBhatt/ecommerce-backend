import asyncio

from sqlalchemy.engine import make_url

from app.core.config import settings
from app.database.database import AsyncSessionLocal, async_engine
from scripts.admin_bootstrap import bootstrap_admin


def validate_development_database() -> str:
    """Ensure admin promotion targets a local development database."""

    if settings.APP_ENV != "development":
        raise RuntimeError(
            "Development administrator bootstrap is allowed only in development."
        )

    database_url = make_url(settings.DATABASE_URL)
    database_name = database_url.database
    database_host = database_url.host

    if not database_name:
        raise RuntimeError("Database name could not be determined.")

    if database_host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError(
            "Development bootstrap is restricted to a local database host."
        )

    if database_name != settings.POSTGRES_DB:
        raise RuntimeError(
            "DATABASE_URL database does not match POSTGRES_DB. Refusing to continue."
        )

    if settings.TEST_DATABASE_URL:
        test_database = make_url(settings.TEST_DATABASE_URL).database

        if database_name == test_database:
            raise RuntimeError(
                "Refusing to bootstrap an administrator in the test database."
            )

    if "test" in database_name.lower().split("_"):
        raise RuntimeError(
            "Database name indicates a test database. Refusing to continue."
        )

    return database_name


async def main() -> None:
    try:
        database_name = validate_development_database()

        print("\nDevelopment Administrator Bootstrap")
        print("-----------------------------------")
        print(f"Target database: {database_name}")
        print("Database host: local")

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

        confirmation = input("Type PROMOTE to assign the ADMIN role: ").strip()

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
