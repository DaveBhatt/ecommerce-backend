import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.category import Category
from app.models.product import Product
from app.repositories.product_repository import product_repository


@pytest.mark.anyio
async def test_concurrent_stock_decrements_prevent_overselling(test_engine):
    """
    Two concurrent transactions attempt to purchase 4 units each
    when only 5 units are available.

    Exactly one transaction should succeed.
    Final stock must be 1, never negative.
    """

    session_factory = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False,
    )

    unique_id = uuid4().hex

    category = Category(
        name=f"Concurrency Category {unique_id}",
        slug=f"concurrency-category-{unique_id}",
        description="Category for inventory concurrency testing.",
    )

    async with session_factory() as setup_session:
        setup_session.add(category)
        await setup_session.flush()

        product = Product(
            name=f"Concurrency Product {unique_id}",
            slug=f"concurrency-product-{unique_id}",
            sku=f"CONC-{unique_id}",
            price=100.00,
            stock_quantity=5,
            category_id=category.id,
        )

        setup_session.add(product)
        await setup_session.commit()

        product_id = product.id
        category_id = category.id

    # Synchronize both transactions before they attempt the update.
    ready = 0
    start_event = asyncio.Event()
    ready_lock = asyncio.Lock()

    async def attempt_purchase():
        nonlocal ready

        async with session_factory() as session:
            async with ready_lock:
                ready += 1

                if ready == 2:
                    start_event.set()

            await start_event.wait()

            updated_product = await product_repository.decrement_stock(
                db=session,
                product_id=product_id,
                quantity=4,
            )

            if updated_product is None:
                await session.rollback()
                return False

            await session.commit()
            return True

    try:
        results = await asyncio.gather(
            attempt_purchase(),
            attempt_purchase(),
        )

        assert results.count(True) == 1
        assert results.count(False) == 1

        async with session_factory() as verification_session:
            result = await verification_session.execute(
                select(Product.stock_quantity).where(
                    Product.id == product_id
                )
            )

            final_stock = result.scalar_one()

        assert final_stock == 1

    finally:
        async with session_factory() as cleanup_session:
            await cleanup_session.execute(
                delete(Product).where(Product.id == product_id)
            )

            await cleanup_session.execute(
                delete(Category).where(Category.id == category_id)
            )

            await cleanup_session.commit()