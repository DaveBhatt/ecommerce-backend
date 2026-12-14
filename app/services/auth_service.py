from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password_and_update,
)
from app.exceptions.auth import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    UsernameAlreadyExistsError,
)
from app.models.user import User
from app.models.user_role import UserRole
from app.repositories.role_repository import RoleRepository, role_repository
from app.repositories.user_repository import UserRepository, user_repository
from app.repositories.user_role_repository import (
    UserRoleRepository,
    user_role_repository,
)
from app.schemas import UserCreate


class AuthService:
    def __init__(
        self,
        user_repository: UserRepository,
        role_repository: RoleRepository,
        user_role_repository: UserRoleRepository,
    ):
        self.user_repository = user_repository
        self.role_repository = role_repository
        self.user_role_repository = user_role_repository

    async def register_user(
        self,
        db: AsyncSession,
        user_data: UserCreate,
    ) -> User:

        existing_email = await self.user_repository.get_by_email(
            db,
            user_data.email,
        )

        if existing_email:
            raise EmailAlreadyExistsError()

        existing_username = await self.user_repository.get_by_username(
            db,
            user_data.username,
        )

        if existing_username:
            raise UsernameAlreadyExistsError()

        try:
            customer_role = await self.role_repository.get_by_name(
                db,
                "CUSTOMER",
            )

            if customer_role is None:
                raise RuntimeError(
                    "Required CUSTOMER role is missing from the database."
                )

            hashed_password = hash_password(user_data.password)

            user = User(
                email=user_data.email,
                username=user_data.username,
                hashed_password=hashed_password,
                full_name=user_data.full_name,
            )

            user = await self.user_repository.create(db, user)

            user_role = UserRole(
                user_id=user.id,
                role_id=customer_role.id,
                assigned_by_id=None,
            )

            await self.user_role_repository.create(db, user_role)

            await db.commit()

            user_with_roles = await self.user_repository.get_by_id_with_roles(
                db,
                user.id,
            )

            if user_with_roles is None:
                raise RuntimeError(
                    "Registered user could not be retrieved with assigned roles."
                )

            return user_with_roles

        except Exception:
            await db.rollback()
            raise

    async def authenticate_user(
        self,
        db: AsyncSession,
        email: str,
        password: str,
    ) -> str:
        """This method:
        looks up the user
        verifies the password
        creates a JWT
        returns the token"""

        user = await self.user_repository.get_by_email(
            db,
            email,
        )

        if user is None:
            raise InvalidCredentialsError()

        is_valid, updated_hash = verify_password_and_update(
            password,
            user.hashed_password,
        )

        if not is_valid or not user.is_active:
            raise InvalidCredentialsError()

        # Upgrade lagacy password hashes after successful authentication.
        if updated_hash is not None:
            user.hashed_password = updated_hash
            await db.commit()

        return create_access_token(
            {
                "sub": str(user.id),
                "email": user.email,
            }
        )


auth_service = AuthService(
    user_repository=user_repository,
    role_repository=role_repository,
    user_role_repository=user_role_repository,
)
