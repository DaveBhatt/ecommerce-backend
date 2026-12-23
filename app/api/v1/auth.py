from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.responses import COMMON_ERROR_RESPONSES, problem_response
from app.core.config import settings
from app.database.session import get_async_db
from app.dependencies.rate_limit import rate_limit
from app.exceptions.auth import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UsernameAlreadyExistsError,
)
from app.schemas import Token, UserCreate, UserLogin, UserResponse
from app.schemas.user import RefreshTokenRequest
from app.services.auth_service import auth_service

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
    responses=COMMON_ERROR_RESPONSES,
)


@router.post(
    "/register",
    response_model=UserResponse,
    dependencies=[
        Depends(
            rate_limit(
                scope="auth-register",
                limit=settings.RATE_LIMIT_REGISTER_REQUESTS,
                window_seconds=settings.RATE_LIMIT_REGISTER_WINDOW_SECONDS,
            )
        )
    ],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description=(
        "Create a new user account using the supplied registration details. "
        "The email address and username must be unique. "
        "Returns the newly created user profile."
    ),
    responses={
        201: {
            "description": (
                "User account created successfully. Returns the new user profile."
            ),
        },
        409: problem_response("Email or username already exists."),
        429: problem_response("Rate limit exceeded. Please try again later."),
        503: problem_response("The rate-limiting service is temporarily unavailable."),
    },
)
async def register(
    user: UserCreate,
    db: AsyncSession = Depends(get_async_db),
):

    try:
        return await auth_service.register_user(
            db,
            user,
        )

    except EmailAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    except UsernameAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists",
        )


@router.post(
    "/login",
    response_model=Token,
    dependencies=[
        Depends(
            rate_limit(
                scope="auth-login",
                limit=settings.RATE_LIMIT_LOGIN_REQUESTS,
                window_seconds=settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
            )
        )
    ],
    summary="Authenticate a user",
    description=(
        "Authenticate an existing user using their email address and password. "
        "Returns a JWT access token that can be used to access protected "
        "API endpoints through Bearer authentication."
    ),
    responses={
        200: {
            "description": (
                "Authentication successful. Returns a JWT access token "
                "and its token type."
            ),
        },
        401: problem_response("Invalid email or password."),
        429: problem_response("Rate limit exceeded. Please try again later."),
        503: problem_response("The rate-limiting service is temporarily unavailable."),
    },
)
async def login(
    credentials: UserLogin,
    db: AsyncSession = Depends(get_async_db),
):

    try:
        access_token, refresh_token = await auth_service.authenticate_user(
            db,
            credentials.email,
            credentials.password,
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )


@router.post(
    "/refresh",
    response_model=Token,
    dependencies=[
        Depends(
            rate_limit(
                scope="auth-refresh",
                limit=settings.RATE_LIMIT_LOGIN_REQUESTS,
                window_seconds=settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
            )
        )
    ],
    summary="Refresh authentication tokens",
    description=(
        "Exchange a valid refresh token for a new access token and "
        "a rotated refresh token. The previous refresh token becomes "
        "invalid after successful rotation."
    ),
    responses={
        200: {
            "description": "Tokens refreshed successfully.",
        },
        401: problem_response(
            "The refresh token is invalid, expired, revoked, or reused."
        ),
        429: problem_response("Rate limit exceeded. Please try again later."),
        503: problem_response("The rate-limiting service is temporarily unavailable."),
    },
)
async def refresh_tokens(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_async_db),
):
    try:
        access_token, refresh_token = await auth_service.rotate_refresh_token(
            db,
            request.refresh_token,
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    except InvalidRefreshTokenError, RefreshTokenReuseError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(
            rate_limit(
                scope="auth-logout",
                limit=settings.RATE_LIMIT_LOGIN_REQUESTS,
                window_seconds=settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
            )
        )
    ],
    summary="Log out a user",
    description=(
        "Revoke the supplied refresh token. Repeated logout requests "
        "for an already-revoked token are treated as successful."
    ),
    responses={
        204: {
            "description": "Refresh token revoked successfully.",
        },
        401: problem_response("The refresh token is invalid."),
        429: problem_response("Rate limit exceeded. Please try again later."),
        503: problem_response("The rate-limiting service is temporarily unavailable."),
    },
)
async def logout(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_async_db),
):
    try:
        await auth_service.revoke_refresh_token(
            db,
            request.refresh_token,
        )

        return None

    except InvalidRefreshTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
