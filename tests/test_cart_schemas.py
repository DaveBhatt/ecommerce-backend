import pytest
from pydantic import ValidationError

from app.schemas.cart import AddCartItemRequest, UpdateCartItemRequest

VALID_PRODUCT_ID = "550e8400-e29b-41d4-a716-446655440001"


@pytest.mark.parametrize(
    "quantity",
    [0, -1, -10],
)
def test_add_cart_item_rejects_non_positive_quantity(quantity: int):
    with pytest.raises(ValidationError):
        AddCartItemRequest(
            product_id=VALID_PRODUCT_ID,
            quantity=quantity,
        )


@pytest.mark.parametrize(
    "quantity",
    [1.0, 2.5, "2", True],
)
def test_add_cart_item_rejects_non_integer_quantity(quantity):
    with pytest.raises(ValidationError):
        AddCartItemRequest(
            product_id=VALID_PRODUCT_ID,
            quantity=quantity,
        )


@pytest.mark.parametrize(
    "quantity",
    [-1, -10],
)
def test_update_cart_item_rejects_negative_quantity(quantity: int):
    with pytest.raises(ValidationError):
        UpdateCartItemRequest(quantity=quantity)


@pytest.mark.parametrize(
    "quantity",
    [1.0, 2.5, "2", True],
)
def test_update_cart_item_rejects_non_integer_quantity(quantity):
    with pytest.raises(ValidationError):
        UpdateCartItemRequest(quantity=quantity)


def test_add_cart_item_accepts_valid_quantity():
    request = AddCartItemRequest(
        product_id=VALID_PRODUCT_ID,
        quantity=2,
    )

    assert request.quantity == 2


def test_update_cart_item_accepts_zero_quantity():
    request = UpdateCartItemRequest(quantity=0)

    assert request.quantity == 0


def test_cart_item_rejects_invalid_product_uuid():
    with pytest.raises(ValidationError):
        AddCartItemRequest(
            product_id="not-a-valid-uuid",
            quantity=1,
        )
