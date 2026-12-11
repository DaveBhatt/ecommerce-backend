from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.responses import COMMON_ERROR_RESPONSES, problem_response
from app.database.session import get_async_db
from app.dependencies.auth import get_current_user
from app.dependencies.permissions import require_role
from app.models.order import OrderStatus as ModelOrderStatus
from app.models.user import User
from app.schemas.order import (
    CreateOrderRequest,
    OrderResponse,
    OrderSummaryResponse,
    UpdateOrderStatusRequest,
)
from app.schemas.order import OrderStatus as OrderStatusFilter
from app.schemas.pagination import PaginatedResponse, PaginationParams
from app.services.order_service import order_service

router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
    responses={
        **COMMON_ERROR_RESPONSES,
        401: problem_response("Authentication required."),
        404: problem_response("Order not found."),
        400: problem_response("The order request could not be processed."),
    },
)


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new order",
    description=(
        "Create a new order for the currently authenticated user. "
        "The order is generated from the user's shopping cart using "
        "the supplied order details. Returns the newly created order."
    ),
    responses={
        201: {
            "description": (
                "Order created successfully. "
                "Returns the newly created order and its items."
            ),
        },
    },
)
async def create_order(
    order_data: CreateOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await order_service.create_order(
        db=db,
        user_id=current_user.id,
        order_data=order_data,
    )


@router.get(
    "",
    response_model=PaginatedResponse[OrderSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="List the current user's orders",
    description=(
        "Retrieve a paginated list of orders belonging to the currently "
        "authenticated user. Supports pagination through page and size "
        "query parameters. Returns order summaries and pagination metadata."
    ),
    responses={
        200: {
            "description": (
                "Orders retrieved successfully. "
                "Returns paginated order summaries and pagination metadata."
            ),
        },
    },
)
async def get_orders(
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await order_service.get_user_orders(
        db=db,
        user_id=current_user.id,
        page=pagination.page,
        size=pagination.size,
    )


@router.get(
    "/admin",
    response_model=PaginatedResponse[OrderSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="List all orders",
    description=(
        "Retrieve a paginated list of orders across all customers. "
        "This endpoint is restricted to administrators. "
        "Supports pagination and optional filtering by order status."
    ),
    responses={
        200: {
            "description": (
                "Orders retrieved successfully. "
                "Returns paginated order summaries across all customers."
            ),
        },
        403: problem_response("Administrator role required."),
    },
)
async def get_all_orders(
    pagination: PaginationParams = Depends(),
    order_status: OrderStatusFilter | None = None,
    current_user: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
):
    return await order_service.get_all_orders(
        db=db,
        page=pagination.page,
        size=pagination.size,
        order_status=(
            ModelOrderStatus(order_status.value) if order_status is not None else None
        ),
    )


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Get an order by ID",
    description=(
        "Retrieve the details of a specific order using its UUID. "
        "Users can only access orders belonging to their own account. "
        "Returns the complete order details if the order exists."
    ),
    responses={
        200: {
            "description": (
                "Order retrieved successfully. Returns the complete order details."
            ),
        },
    },
)
async def get_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await order_service.get_order(
        db=db,
        order_id=order_id,
        user_id=current_user.id,
    )


@router.patch(
    "/{order_id}/status",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Update order status",
    description=(
        "Update the status of an existing order. "
        "This operation is restricted to administrators. "
        "Valid status transitions are enforced by the order service."
    ),
    responses={
        200: {
            "description": (
                "Order status updated successfully. Returns the updated order details."
            ),
        },
    },
)
async def update_order_status(
    order_id: UUID,
    status_data: UpdateOrderStatusRequest,
    current_user: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
):
    return await order_service.update_status(
        db=db,
        order_id=order_id,
        new_status=ModelOrderStatus(status_data.status.value),
    )


@router.post(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel an order",
    description=(
        "Cancel an existing order belonging to the currently authenticated "
        "user. The order must satisfy the application's cancellation rules. "
        "Returns the updated order after successful cancellation."
    ),
    responses={
        200: {
            "description": (
                "Order cancelled successfully. Returns the updated order details."
            ),
        },
    },
)
async def cancel_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await order_service.cancel_order(
        db=db,
        order_id=order_id,
        user_id=current_user.id,
    )
