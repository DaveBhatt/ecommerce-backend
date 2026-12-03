import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.exceptions.order import InvalidOrderStatusTransitionError
from app.models.category import Category
from app.models.order import Order, OrderStatus
from app.models.order_item import OrderItem
from app.models.product import Product
from app.models.user import User
from app.services.order_service import order_service


@pytest.mark.anyio
async def test_concurrent_order_cancellation_restores_inventory_once(
    test_engine,
):
    """
    Two concurrent requests attempt to cancel the same order.

    Only one cancellation should succeed, and inventory must
    be restored exactly once.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    unique_id = uuid4().hex

    # Create test records using an independent committed transaction.
    async with session_factory() as setup_session:
        user = User(
            email=f"cancel-{unique_id}@example.com",
            username=f"cancel-{unique_id}",
            hashed_password="test-hashed-password",
        )

        category = Category(
            name=f"Cancellation Category {unique_id}",
            slug=f"cancellation-category-{unique_id}",
        )

        setup_session.add_all([user, category])
        await setup_session.flush()

        product = Product(
            name=f"Cancellation Product {unique_id}",
            slug=f"cancellation-product-{unique_id}",
            sku=f"CANCEL-{unique_id}",
            price=Decimal("100.00"),
            stock_quantity=3,
            category_id=category.id,
        )

        setup_session.add(product)
        await setup_session.flush()

        order = Order(
            user_id=user.id,
            status=OrderStatus.PENDING,
            total_amount=Decimal("200.00"),
            shipping_address="Test Address",
        )

        order.order_items.append(
            OrderItem(
                product_id=product.id,
                quantity=2,
                unit_price=Decimal("100.00"),
                subtotal=Decimal("200.00"),
            )
        )

        setup_session.add(order)
        await setup_session.commit()

        user_id = user.id
        order_id = order.id
        product_id = product.id
        category_id = category.id

    ready = 0
    ready_lock = asyncio.Lock()
    start_event = asyncio.Event()

    async def attempt_cancellation():
        nonlocal ready

        async with session_factory() as session:

            async with ready_lock:
                ready += 1

                if ready == 2:
                    start_event.set()

            await start_event.wait()

            try:
                await order_service.cancel_order(
                    db=session,
                    order_id=order_id,
                    user_id=user_id,
                )

                return True

            except InvalidOrderStatusTransitionError:
                await session.rollback()
                return False

    try:
        results = await asyncio.gather(
            attempt_cancellation(),
            attempt_cancellation(),
        )

        # Exactly one cancellation should succeed.
        assert results.count(True) == 1
        assert results.count(False) == 1

        # Verify the final database state.
        async with session_factory() as verification_session:

            order_result = await verification_session.execute(
                select(Order.status).where(Order.id == order_id)
            )

            final_status = order_result.scalar_one()

            stock_result = await verification_session.execute(
                select(Product.stock_quantity).where(
                    Product.id == product_id
                )
            )

            final_stock = stock_result.scalar_one()

        assert final_status == OrderStatus.CANCELLED

        # Initial stock: 3
        # Ordered quantity: 2
        # Expected final stock: 5 (not 7)
        assert final_stock == 5

    finally:
        async with session_factory() as cleanup_session:

            await cleanup_session.execute(
                delete(Order).where(Order.id == order_id)
            )

            await cleanup_session.execute(
                delete(Product).where(Product.id == product_id)
            )

            await cleanup_session.execute(
                delete(Category).where(Category.id == category_id)
            )

            await cleanup_session.execute(
                delete(User).where(User.id == user_id)
            )

            await cleanup_session.commit()
