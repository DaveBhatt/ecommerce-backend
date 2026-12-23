# mypy: ignore-errors
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exception_handlers import (
    cart_item_not_found_handler,
    cart_not_found_handler,
    empty_cart_handler,
    general_exception_handler,
    http_exception_handler,
    insufficient_stock_handler,
    invalid_order_status_transition_handler,
    order_not_found_handler,
    product_inactive_handler,
    product_not_found_handler,
    rate_limit_exceeded_handler,
    rate_limit_service_unavailable_handler,
    validation_exception_handler,
)
from app.core.logging import setup_logging
from app.core.redis_client import create_redis_client
from app.database.database import async_engine
from app.exceptions.cart import CartItemNotFoundError, CartNotFoundError
from app.exceptions.order import (
    EmptyCartError,
    InvalidOrderStatusTransitionError,
    OrderNotFoundError,
)
from app.exceptions.product import (
    InsufficientStockError,
    ProductInactiveError,
    ProductNotFoundError,
)
from app.exceptions.rate_limit import (
    RateLimitExceededError,
    RateLimitServiceUnavailableError,
)
from app.middleware.request_logging import RequestLoggingMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.schemas.error import ProblemDetails

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_client = create_redis_client()

    app.state.redis = redis_client

    try:
        await redis_client.ping()

        yield

    finally:
        try:
            await redis_client.aclose()
        finally:
            await async_engine.dispose()


app = FastAPI(
    lifespan=lifespan,
    title="E-commerce Backend API",
    description="""
    A production-oriented E-commerce Backend API built with Python and FastAPI.

    ## Overview

    This application provides backend functionality for an e-commerce platform,
    including user authentication, product and category management, shopping
    carts, order processing, and inventory management.

    ## Architecture

    - **API Layer:** Handles HTTP requests, validation, and responses.
    - **Service Layer:** Implements business logic and transaction workflows.
    - **Repository Layer:** Handles database access and queries.
    - **Database Layer:** Uses PostgreSQL with SQLAlchemy 2.0 Async ORM.

    ## Authentication

    Protected endpoints require JWT Bearer authentication.

    ## Error Handling

    API errors follow RFC 9457 Problem Details and use the
    `application/problem+json` media type.

    ## API Versioning

    The current API is available under `/api/v1`.
    """,
    version="0.1.0",
    openapi_tags=[
        {
            "name": "General",
            "description": ("General API information and service health checks."),
        },
        {
            "name": "Authentication",
            "description": (
                "User registration and authentication. "
                "Provides JWT access tokens for protected API endpoints."
            ),
        },
        {
            "name": "Users",
            "description": (
                "Authenticated user operations, including retrieving "
                "the current user's profile."
            ),
        },
        {
            "name": "Products",
            "description": (
                "Product catalog management, including product creation, "
                "retrieval, updates, deletion, and availability."
            ),
        },
        {
            "name": "Categories",
            "description": (
                "Manage product categories and retrieve category information."
            ),
        },
        {
            "name": "Cart",
            "description": (
                "Shopping cart operations, including adding products, "
                "updating quantities, removing items, and clearing the cart."
            ),
        },
        {
            "name": "Orders",
            "description": (
                "Order processing, order history, order retrieval, "
                "and order cancellation."
            ),
        },
    ],
)

# Register application-wide middleware.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=settings.CORS_ALLOW_METHODS,
    allow_headers=settings.CORS_ALLOW_HEADERS,
    allow_credentials=False,
    expose_headers=["retry-After", "X-Request-ID"],
)

app.add_exception_handler(
    InvalidOrderStatusTransitionError,
    invalid_order_status_transition_handler,
)

# Exception handlers for specific errors
app.add_exception_handler(
    OrderNotFoundError,
    order_not_found_handler,
)

app.add_exception_handler(
    EmptyCartError,
    empty_cart_handler,
)

app.add_exception_handler(
    CartNotFoundError,
    cart_not_found_handler,
)

app.add_exception_handler(
    ProductNotFoundError,
    product_not_found_handler,
)

app.add_exception_handler(
    ProductInactiveError,
    product_inactive_handler,
)

app.add_exception_handler(
    InsufficientStockError,
    insufficient_stock_handler,
)

app.add_exception_handler(
    CartItemNotFoundError,
    cart_item_not_found_handler,
)

# Register global exception handlers
app.add_exception_handler(
    StarletteHTTPException,
    http_exception_handler,
)

app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler,
)

app.add_exception_handler(
    RateLimitExceededError,
    rate_limit_exceeded_handler,
)

app.add_exception_handler(
    RateLimitServiceUnavailableError,
    rate_limit_service_unavailable_handler,
)

app.add_exception_handler(
    Exception,
    general_exception_handler,
)


@app.get(
    "/",
    tags=["General"],
    summary="API root",
    description=(
        "Welcome endpoint that confirms the E-commerce Backend API "
        "application is running."
    ),
)
async def root():
    return {"message": "Welcome to the E-commerce Backend API!"}


async def check_database_connection() -> bool:
    """
    Check whether the application can connect to PostgreSQL.
    """
    try:
        async with async_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

        return True

    except SQLAlchemyError:
        return False


async def check_redis_connection(redis_client: Redis) -> bool:
    """
    Check whether the application can connect to Redis.
    """
    try:
        await redis_client.ping()
        return True

    except RedisError:
        return False


@app.get(
    "/health/live",
    tags=["General"],
    summary="Check application liveness",
    description=(
        "Confirms that the application process is running. "
        "Does not check external dependencies."
    ),
)
async def health_live():
    return {
        "status": "alive",
    }


@app.get(
    "/health/ready",
    tags=["General"],
    summary="Check application readiness",
    description=(
        "Checks whether the application can access PostgreSQL and Redis. "
        "Returns HTTP 503 if either dependency is unavailable."
    ),
)
async def health_ready(request: Request):
    database_connected = await check_database_connection()
    redis_connected = await check_redis_connection(request.app.state.redis)

    if database_connected and redis_connected:
        return {
            "status": "ready",
            "database": "connected",
            "redis": "connected",
        }

    return JSONResponse(
        status_code=503,
        content={
            "status": "not_ready",
            "database": ("connected" if database_connected else "disconnected"),
            "redis": "connected" if redis_connected else "disconnected",
        },
    )


@app.get(
    "/health",
    tags=["General"],
    summary="Check API and database health",
    description=(
        "Backward-compatible health endpoint that checks database connectivity."
    ),
)
async def health():
    if await check_database_connection():
        return {
            "status": "healthy",
            "database": "connected",
        }

    return JSONResponse(
        status_code=503,
        content={
            "status": "unhealthy",
            "database": "disconnected",
        },
    )


app.include_router(
    api_router,
    prefix="/api/v1",
)


def custom_openapi():
    """
    Generate the OpenAPI schema and register
    the reusable RFC 9457 ProblemDetails component.
    """

    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=app.openapi_tags,
    )

    openapi_schema.setdefault("components", {}).setdefault("schemas", {})[
        "ProblemDetails"
    ] = ProblemDetails.model_json_schema()

    app.openapi_schema = openapi_schema

    return app.openapi_schema


app.openapi = custom_openapi
