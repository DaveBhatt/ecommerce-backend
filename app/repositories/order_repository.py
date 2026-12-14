from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem


class OrderRepository:
    async def create(
        self,
        db: AsyncSession,
        order: Order,
    ) -> Order:
        db.add(order)
        await db.flush()
        return order

    async def get_by_id(
        self,
        db: AsyncSession,
        order_id: UUID,
    ) -> Order | None:
        """Finds an order with the given ID."""

        result = await db.execute(
            select(Order)
            .options(selectinload(Order.order_items).selectinload(OrderItem.product))
            .where(Order.id == order_id)
        )

        return result.scalar_one_or_none()

    async def get_by_id_for_user(
        self,
        db: AsyncSession,
        order_id: UUID,
        user_id: UUID,
    ) -> Order | None:
        """
        Find an order belonging to a specific user.

        Order ID matches?
               |
               v
            YES
               |
               v
        User ID matches?
               |
               v
            YES
               |
               v
        Return order.

        If either condition fails, return None.
        """

        result = await db.execute(
            select(Order)
            .options(selectinload(Order.order_items).selectinload(OrderItem.product))
            .where(
                Order.id == order_id,
                Order.user_id == user_id,
            )
        )
        # This query uses selectinload() to eagerly load the order_items and their associated products in a single query.

        return result.scalar_one_or_none()

    async def cancel_if_cancellable(
        self,
        db: AsyncSession,
        order_id: UUID,
        user_id: UUID,
    ) -> bool:
        """
        Atomically transition an order to CANCELLED.

        Returns True if the transition succeeds.
        Returns False if the order is no longer cancellable.

        The caller is responsible for committing or rolling back.
        """

        statement = (
            update(Order)
            .where(
                Order.id == order_id,
                Order.user_id == user_id,
                Order.status.in_([OrderStatus.PENDING, OrderStatus.PAID]),
            )
            .values(status=OrderStatus.CANCELLED)
            .returning(Order.id)
            .execution_options(synchronize_session="fetch")
        )

        result = await db.execute(statement)

        return result.scalar_one_or_none() is not None

    async def get_all_by_user_id(
        self,
        db: AsyncSession,
        user_id: UUID,
        skip: int = 0,
        limit: int = 10,
    ) -> list[Order]:
        """Finds all orders for the given user seperated by pagination."""

        result = await db.execute(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(
                Order.created_at.desc(),
                Order.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )

        return list(result.scalars().all())

    async def count_by_user_id(
        self,
        db: AsyncSession,
        user_id: UUID,
    ) -> int:

        result = await db.execute(
            select(func.count(Order.id)).where(Order.user_id == user_id)
        )

        return result.scalar_one()

    async def get_all(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 10,
        order_status: OrderStatus | None = None,
    ) -> list[Order]:
        """Retrieve orders across all customers with optional status filtering."""

        statement = select(Order)

        if order_status is not None:
            statement = statement.where(Order.status == order_status)

        statement = (
            statement.order_by(
                Order.created_at.desc(),
                Order.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )

        result = await db.execute(statement)

        return list(result.scalars().all())

    async def count_all(
        self,
        db: AsyncSession,
        order_status: OrderStatus | None = None,
    ) -> int:
        """Count orders across all customers with optional status filtering"""

        statement = select(func.count(Order.id))

        if order_status is not None:
            statement = statement.where(Order.status == order_status)

        result = await db.execute(statement)

        return result.scalar_one()


order_repository = OrderRepository()
