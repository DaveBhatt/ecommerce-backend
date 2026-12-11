import pytest
from pydantic import ValidationError

from app.schemas.order import CreateOrderRequest


def test_shipping_address_is_trimmed():
    request = CreateOrderRequest(
        shipping_address="  123 Main Street, Dehradun  ",
    )

    assert request.shipping_address == "123 Main Street, Dehradun"


@pytest.mark.parametrize(
    "shipping_address",
    [
        "",
        " ",
        "         ",
        "123456789",
        "  123456789  ",
    ],
)
def test_shipping_address_rejects_values_shorter_than_minimum(
    shipping_address: str,
):
    with pytest.raises(ValidationError):
        CreateOrderRequest(
            shipping_address=shipping_address,
        )


def test_shipping_address_accepts_minimum_length():
    address = "1234567890"

    request = CreateOrderRequest(
        shipping_address=address,
    )

    assert request.shipping_address == address


def test_shipping_address_accepts_maximum_length():
    address = "A" * 500

    request = CreateOrderRequest(
        shipping_address=address,
    )

    assert request.shipping_address == address


def test_shipping_address_rejects_values_longer_than_maximum():
    address = "A" * 501

    with pytest.raises(ValidationError):
        CreateOrderRequest(
            shipping_address=address,
        )
