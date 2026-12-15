from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.refresh_tokens import (
    generate_refresh_token,
    generate_token_family_id,
    get_refresh_token_expiry,
    hash_refresh_token,
    is_refresh_token_expired,
)
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password_and_update,
)
from app.exceptions.auth import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UsernameAlreadyExistsError,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_role import UserRole
from app.repositories.refresh_token_repository import (
    RefreshTokenRepository,
    refresh_token_repository,
)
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
        refresh_token_repository: RefreshTokenRepository,
    ):
        self.user_repository = user_repository
        self.role_repository = role_repository
        self.user_role_repository = user_role_repository
        self.refresh_token_repository = refresh_token_repository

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

    async def _create_refresh_token(
        self,
        db: AsyncSession,
        user_id: UUID,
        family_id: UUID | None = None,
    ) -> tuple[str, RefreshToken]:
        """Generate and persist a new refresh token."""

        raw_token = generate_refresh_token()

        refresh_token = RefreshToken(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_token),
            family_id=family_id or generate_token_family_id(),
            expires_at=get_refresh_token_expiry(),
        )

        await self.refresh_token_repository.create(
            db,
            refresh_token,
        )

        return raw_token, refresh_token

    async def _revoke_token_family(
        self,
        db: AsyncSession,
        family_id: UUID,
    ) -> None:
        """Revoke every refresh token belonging to a token family."""

        tokens = await self.refresh_token_repository.get_by_family_id(
            db,
            family_id,
            for_update=True,
        )

        revoked_at = datetime.now(timezone.utc)

        for token in tokens:
            if token.revoked_at is None:
                token.revoked_at = revoked_at

        await self.refresh_token_repository.save(db)

    async def authenticate_user(
        self,
        db: AsyncSession,
        email: str,
        password: str,
    ) -> tuple[str, str]:
        """
        Authenticate a user and issue an access/refresh token pair.
        """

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

        try:
            # Upgrade legacy password hashes when necessary.
            if updated_hash is not None:
                user.hashed_password = updated_hash

            refresh_token, _ = await self._create_refresh_token(
                db,
                user.id,
            )

            access_token = create_access_token(
                {
                    "sub": str(user.id),
                    "email": user.email,
                }
            )

            await db.commit()

            return access_token, refresh_token

        except Exception:
            await db.rollback()
            raise

    async def revoke_refresh_token(
        self,
        db: AsyncSession,
        raw_token: str,
    ) -> None:
        """
        Revoke a refresh token.

        Repeated logout requests are treated as successful if the
        token has already been revoked.
        """

        token_hash = hash_refresh_token(raw_token)

        try:
            # First lookup: discover the token family.
            refresh_token = await self.refresh_token_repository.get_by_hash(
                db,
                token_hash,
            )

            if refresh_token is None:
                raise InvalidRefreshTokenError()

            # Serialize operations affecting this token family.
            await self.refresh_token_repository.lock_token_family(
                db,
                refresh_token.family_id,
            )

            # Second lookup: acquire the row lock after the family lock.
            refresh_token = await self.refresh_token_repository.get_by_hash(
                db,
                token_hash,
                for_update=True,
            )

            if refresh_token is None:
                raise InvalidRefreshTokenError()

            if refresh_token.replaced_by_id is not None:
                # A previously rotated token was presented during logout.
                # Revoke the entire family to invalidate any active descendants.
                await self._revoke_token_family(
                    db,
                    refresh_token.family_id,
                )

            elif refresh_token.revoked_at is None:
                refresh_token.revoked_at = datetime.now(timezone.utc)

            await self.refresh_token_repository.save(db)
            await db.commit()

        except Exception:
            if db.in_transaction():
                await db.rollback()
            raise

    async def rotate_refresh_token(
        self,
        db: AsyncSession,
        raw_token: str,
    ) -> tuple[str, str]:
        """
        Validate and rotate a refresh token.

        Reuse of a previously rotated token revokes its entire family.
        """

        token_hash = hash_refresh_token(raw_token)

        try:
            # First lookup: discover the token family.
            current_token = await self.refresh_token_repository.get_by_hash(
                db,
                token_hash,
            )

            if current_token is None:
                raise InvalidRefreshTokenError()

            # Serialize all operations within this token family.
            await self.refresh_token_repository.lock_token_family(
                db,
                current_token.family_id,
            )

            # Second lookup: acquire the row lock after the family lock.
            current_token = await self.refresh_token_repository.get_by_hash(
                db,
                token_hash,
                for_update=True,
            )

            if current_token is None:
                raise InvalidRefreshTokenError()

            # A previously rotated token is being reused.
            if current_token.replaced_by_id is not None:
                await self._revoke_token_family(
                    db,
                    current_token.family_id,
                )

                # Persist the security action before returning an error.
                await db.commit()

                raise RefreshTokenReuseError()

            if current_token.revoked_at is not None:
                raise InvalidRefreshTokenError()

            if is_refresh_token_expired(current_token.expires_at):
                raise InvalidRefreshTokenError()

            user = await self.user_repository.get_by_id(
                db,
                current_token.user_id,
            )

            if user is None or not user.is_active:
                await self._revoke_token_family(
                    db,
                    current_token.family_id,
                )

                await db.commit()

                raise InvalidRefreshTokenError()

            # Create the replacement in the same token family.
            new_raw_token, new_token = await self._create_refresh_token(
                db,
                user.id,
                family_id=current_token.family_id,
            )

            # Mark the old token as consumed.
            current_token.revoked_at = datetime.now(timezone.utc)
            current_token.replaced_by_id = new_token.id

            access_token = create_access_token(
                {
                    "sub": str(user.id),
                    "email": user.email,
                }
            )

            await db.commit()

            return access_token, new_raw_token

        except Exception:
            if db.in_transaction():
                await db.rollback()
            raise


auth_service = AuthService(
    user_repository=user_repository,
    role_repository=role_repository,
    user_role_repository=user_role_repository,
    refresh_token_repository=refresh_token_repository,
)
