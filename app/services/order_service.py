import math
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.exceptions.cart import CartNotFoundError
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
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.repositories.cart_repository import cart_repository
from app.repositories.order_repository import order_repository
from app.repositories.product_repository import product_repository
from app.schemas.order import CreateOrderRequest

ALLOWED_ORDER_TRANSITIONS = {
    OrderStatus.PENDING: {
        OrderStatus.PAID,
        OrderStatus.CANCELLED,
    },
    OrderStatus.PAID: {
        OrderStatus.SHIPPED,
        OrderStatus.CANCELLED,
    },
    OrderStatus.SHIPPED: {
        OrderStatus.DELIVERED,
    },
    OrderStatus.DELIVERED: set(),  # Delivery is final (Terminal State)
    OrderStatus.CANCELLED: set(),  # Cancellation is final (Terminal State)
}


class OrderService:
    def __init__(self):
        """
        Dependency Injection
        Using __init__ makes it easier to swap implementations
        later and improves testability.
        """
        self.cart_repository = cart_repository
        self.order_repository = order_repository
        self.product_repository = product_repository

    async def create_order(
        self,
        db: AsyncSession,
        user_id: UUID,
        order_data: CreateOrderRequest,
    ) -> dict:
        """
        Create an order using a single database transaction.

        POST /orders
             |
             v
        OrderService.create_order()
             |
             +-- Get user's cart
             |
             +-- Check cart is not empty
             |
             +-- Validate products
             |
             +-- Validate available stock
             |
             +-- Calculate order total
             |
             +-- Create Order
             |
             +-- Create OrderItems
             |
             +-- Deduct inventory
             |
             +-- Clear cart
             |
             +-- Flush pending changes
             |
             +-- Reload order and relationships
             |
             +-- Prepare response
             |
             +-- Commit transaction
        """

        logger.info(
            "Creating order for user %s",
            user_id,
        )

        try:
            # Get user's cart with items and products.
            cart = await self.cart_repository.get_cart_with_items(
                db=db,
                user_id=user_id,
            )

            # Validate cart
            if cart is None:
                logger.warning(
                    "Order creation failed. Cart not found for user %s",
                    user_id,
                )
                raise CartNotFoundError()

            # Check for empty cart
            if not cart.cart_items:
                logger.warning(
                    "Order creation failed. Cart is empty for user %s",
                    user_id,
                )
                raise EmptyCartError()

            total_amount = Decimal("0.00")

            # Validate cart items
            for cart_item in cart.cart_items:
                product = cart_item.product

                if product is None:
                    logger.warning(
                        "Product %s not found during checkout",
                        cart_item.product_id,
                    )
                    raise ProductNotFoundError()

                # Check product status
                if not product.is_active:
                    logger.warning(
                        "Checkout failed. Product %s is inactive",
                        product.id,
                    )
                    raise ProductInactiveError()

                # Check stock
                if cart_item.quantity > product.stock_quantity:
                    logger.warning(
                        "Checkout failed. Requested quantity (%s) exceeds stock (%s) for product %s",
                        cart_item.quantity,
                        product.stock_quantity,
                        product.id,
                    )
                    raise InsufficientStockError()

                total_amount += product.price * cart_item.quantity

            # Create Order
            order = Order(
                user_id=user_id,
                status=OrderStatus.PENDING,
                total_amount=total_amount,
                shipping_address=order_data.shipping_address,
            )

            await self.order_repository.create(
                db=db,
                order=order,
            )

            # Create OrderItems and deduct inventory
            for cart_item in cart.cart_items:
                updated_product = await self.product_repository.decrement_stock(
                    db=db, product_id=cart_item.product_id, quantity=cart_item.quantity
                )

                if updated_product is None:
                    raise InsufficientStockError()

                order_item = OrderItem(
                    order_id=order.id,
                    product_id=cart_item.product_id,
                    quantity=cart_item.quantity,
                    unit_price=cart_item.product.price,
                    subtotal=cart_item.product.price * cart_item.quantity,
                )

                db.add(
                    order_item
                )  # This is the equivalent of commit() but without committing the transaction so we can rollback if needed.

            # Clear cart, cart items were explicitly loaded by the repository
            await self.cart_repository.clear_cart(
                db=db,
                cart=cart,
            )

            # Flush pending changes without committing the transaction.
            # This ensures OrderItems and inventory updates are visible to subsequent queries.
            await db.flush()

            # Reload the order with its relationship before committing
            created_order = await self.order_repository.get_by_id_for_user(
                db=db,
                order_id=order.id,
                user_id=user_id,
            )

            if created_order is None:
                raise OrderNotFoundError()

            # Prepare the response before committing
            response = self._to_order_response(created_order)

            # Commit only after all database operations and response preparations succeed.
            await db.commit()

            logger.info(
                "Order created successfully. Order ID: %s User ID: %s Total Amount: %s",
                order.id,
                user_id,
                total_amount,
            )

            return response

        except Exception:
            await db.rollback()

            logger.exception(
                "Order creation failed for user %s",
                user_id,
            )

            raise

    async def get_user_orders(
        self,
        db: AsyncSession,
        user_id: UUID,
        page: int = 1,
        size: int = 10,
    ) -> dict:

        logger.info(
            "Fetching orders for user %s",
            user_id,
        )

        skip = (page - 1) * size

        orders = await self.order_repository.get_all_by_user_id(
            db=db,
            user_id=user_id,
            skip=skip,
            limit=size,
        )

        total = await self.order_repository.count_by_user_id(
            db=db,
            user_id=user_id,
        )

        pages = math.ceil(total / size) if total > 0 else 0

        logger.info(
            f"Retrieved orders for user {user_id}: "
            f"page={page}, size={size}, total={total}"
        )

        return {
            "items": orders,
            "total": total,
            "page": page,
            "size": size,
            "pages": pages,
        }

    async def get_all_orders(
        self,
        db: AsyncSession,
        page: int = 1,
        size: int = 10,
        order_status: OrderStatus | None = None,
    ) -> dict:
        """
        Retrieve orders across all customers with pagination
        and optional status filtering.
        """

        logger.info(
            "Fetching all orders: page=%s, size=%s, status=%s",
            page,
            size,
            order_status,
        )

        skip = (page - 1) * size

        orders = await self.order_repository.get_all(
            db=db,
            skip=skip,
            limit=size,
            order_status=order_status,
        )

        total = await self.order_repository.count_all(
            db=db,
            order_status=order_status,
        )

        pages = math.ceil(total / size) if total > 0 else 0

        logger.info(
            "Retrieved orders: page=%s, size=%s, total=%s",
            page,
            size,
            total,
        )

        return {
            "items": orders,
            "total": total,
            "page": page,
            "size": size,
            "pages": pages,
        }

    async def get_order(
        self,
        db: AsyncSession,
        order_id: UUID,
        user_id: UUID,
    ) -> dict:

        logger.info(
            "Fetching order %s for user %s",
            order_id,
            user_id,
        )

        order = await self.order_repository.get_by_id_for_user(
            db=db,
            order_id=order_id,
            user_id=user_id,
        )

        if order is None:
            logger.warning(
                "Order %s not found for user %s",
                order_id,
                user_id,
            )
            raise OrderNotFoundError()

        return self._to_order_response(order)

    def _to_order_response(
        self,
        order: Order,
    ) -> dict:

        return {
            "id": order.id,
            "user_id": order.user_id,
            "status": order.status,
            "total_amount": order.total_amount,
            "shipping_address": order.shipping_address,
            "items": order.order_items,
            "created_at": order.created_at,
            "updated_at": order.updated_at,
        }

    async def update_status(
        self,
        db: AsyncSession,
        order_id: UUID,
        new_status: OrderStatus,
    ) -> dict:

        logger.info(
            "Updating order %s to status %s",
            order_id,
            new_status,
        )

        order = await self.order_repository.get_by_id(
            db=db,
            order_id=order_id,
        )

        if order is None:
            logger.warning(
                "Order %s not found",
                order_id,
            )
            raise OrderNotFoundError()

        old_status = order.status

        allowed_statuses = ALLOWED_ORDER_TRANSITIONS.get(
            old_status,
            set(),
        )  # The set() is a placeholder for the allowed statuses. It will be replaced with the actual allowed statuses.

        if new_status not in allowed_statuses:
            logger.warning(
                "Invalid order status transition. %s -> %s",
                old_status,
                new_status,
            )
            raise InvalidOrderStatusTransitionError()

        order.status = new_status

        response = self._to_order_response(order)

        try:
            await db.commit()

        except Exception:
            await db.rollback()

            logger.exception(
                "Failed to update order %s status",
                order_id,
            )

            raise

        logger.info(
            "Order %s status updated from %s to %s",
            order_id,
            old_status,
            new_status,
        )

        return response

    async def cancel_order(
        self,
        db: AsyncSession,
        order_id: UUID,
        user_id: UUID,
    ) -> dict:
        """
        Cancel an order and restore inventory atomically.

        POST /orders/{id}/cancel
                  |
                  v
        Authenticate user
                  |
                  v
        Find user's order
                  |
                  v
        Check current order status
                  |
                  v
        Is cancellation allowed?
                  |
                  +-- NO --> Raise an exception
                  |
                  v
        Mark order as CANCELLED
                  |
                  v
        Restore inventory for each order item
                  |
                  v
        Commit transaction
                  |
                  v
        Return updated order
        """

        logger.info(
            "Cancelling order %s for user %s",
            order_id,
            user_id,
        )

        order = await self.order_repository.get_by_id_for_user(
            db=db,
            order_id=order_id,
            user_id=user_id,
        )

        if order is None:
            logger.warning(
                "Order %s not found for user %s",
                order_id,
                user_id,
            )
            raise OrderNotFoundError()

        old_status = order.status

        allowed_statuses = ALLOWED_ORDER_TRANSITIONS.get(
            old_status,
            set(),
        )

        if OrderStatus.CANCELLED not in allowed_statuses:
            logger.warning(
                "Order %s cannot be cancelled from status %s",
                order_id,
                old_status,
            )
            raise InvalidOrderStatusTransitionError()

        try:
            # Atomically transition the order to CANCELLED.
            cancellation_succeeded = await self.order_repository.cancel_if_cancellable(
                db=db,
                order_id=order_id,
                user_id=user_id,
            )

            if not cancellation_succeeded:
                logger.warning(
                    "Order %s could not be cancelled because its status changed",
                    order_id,
                )
                raise InvalidOrderStatusTransitionError()

            # Restore inventory atomically.
            for order_item in order.order_items:
                logger.info(
                    "Restoring stock for product %s by %s units due to cancellation of order %s",
                    order_item.product_id,
                    order_item.quantity,
                    order_id,
                )

                restored = await self.product_repository.increment_stock(
                    db=db,
                    product_id=order_item.product_id,
                    quantity=order_item.quantity,
                )

                if not restored:
                    logger.error(
                        "Could not restore inventory: product %s was not found",
                        order_item.product_id,
                    )
                    raise ProductNotFoundError()

            # Commit order status and inventory restoration together.
            await db.commit()

        except Exception:
            await db.rollback()

            logger.exception(
                "Failed to cancel order %s",
                order_id,
            )

            raise

        logger.info(
            "Order %s cancelled successfully",
            order_id,
        )

        return self._to_order_response(order)


order_service = OrderService()
