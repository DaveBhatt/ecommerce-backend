from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.responses import COMMON_ERROR_RESPONSES, problem_response
from app.database.session import get_async_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.cart import AddCartItemRequest, CartResponse, UpdateCartItemRequest
from app.services.cart_service import cart_service

router = APIRouter(
    prefix="/cart",
    tags=["Cart"],
    responses={
        **COMMON_ERROR_RESPONSES,
        401: problem_response("Authentication required."),
        404: problem_response("Cart or cart item not found."),
        400: problem_response("The cart request could not be processed."),
    },
)


@router.get(
    "",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the current user's cart",
    description=(
        "Retrieve the shopping cart belonging to the currently authenticated user. "
        "Returns the cart and its associated items."
    ),
    responses={
        200: {
            "description": (
                "Cart retrieved successfully. "
                "Returns the current user's cart and its items."
            ),
        },
    },
)
async def get_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await cart_service.get_cart(
        db=db,
        user_id=current_user.id,
    )


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
    summary="Add an item to the cart",
    description=(
        "Add a product to the currently authenticated user's shopping cart. "
        "Specify the product UUID and quantity. "
        "The operation validates product availability and stock."
    ),
    responses={
        200: {
            "description": (
                "Item added successfully. Returns the updated cart with its items."
            ),
        },
    },
)
async def add_item(
    request: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
):

    return await cart_service.add_item(
        db=db,
        user_id=current_user.id,
        product_id=request.product_id,
        quantity=request.quantity,
    )


@router.patch(
    "/items/{cart_item_id}",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
    summary="Update cart item quantity",
    description=(
        "Update the quantity of an existing item in the authenticated user's cart. "
        "Provide the cart item UUID and the new quantity. "
        "Stock availability is validated."
    ),
    responses={
        200: {
            "description": (
                "Cart item quantity updated successfully. Returns the updated cart."
            ),
        },
    },
)
async def update_cart_item(
    cart_item_id: UUID,
    request: UpdateCartItemRequest,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user),
):

    return await cart_service.update_quantity(
        db=db,
        user_id=current_user.id,
        cart_item_id=cart_item_id,
        quantity=request.quantity,
    )


@router.delete(
    "/items/{cart_item_id}",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove an item from the cart",
    description=(
        "Remove a specific item from the authenticated user's shopping cart "
        "using its cart item UUID. Returns the updated cart."
    ),
    responses={
        200: {
            "description": (
                "Cart item removed successfully. Returns the updated cart."
            ),
        },
    },
)
async def remove_cart_item(
    cart_item_id: UUID,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user),
):

    return await cart_service.remove_item(
        db=db,
        user_id=current_user.id,
        cart_item_id=cart_item_id,
    )


@router.delete(
    "",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
    summary="Clear the shopping cart",
    description=(
        "Remove all items from the authenticated user's shopping cart. "
        "Return the updated cart."
    ),
    responses={
        200: {
            "description": (
                "Cart cleared successfully. Returns the cart with no items."
            ),
        },
    },
)
async def clear_cart(
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user),
):

    return await cart_service.clear_cart(
        db=db,
        user_id=current_user.id,
    )
