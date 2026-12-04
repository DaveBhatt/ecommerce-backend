from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from app.dependencies.auth import get_current_user
from app.models.user import User


def require_role(role_name: str) -> Callable:
    """
    Require the authenticated user to have a specific role.
    """

    async def role_checker(
        current_user: User = Depends(get_current_user),
    ) -> User:

        assigned_roles = {
            user_role.role.name
            for user_role in current_user.user_roles
        }

        if role_name not in assigned_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )

        return current_user

    return role_checker